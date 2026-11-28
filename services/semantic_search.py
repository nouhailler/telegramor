"""Recherche sémantique locale : implémentation de `database.semantic.SemanticProvider`
avec un modèle d'embeddings exécuté par Ollama sur cet ordinateur.

- Facultative et désactivée par défaut : sans Ollama, la recherche plein texte
  (FTS5) fonctionne exactement comme avant.
- Les vecteurs sont stockés dans `message_embeddings` (un par message, avec le
  nom du modèle) ; l'indexation est incrémentale, interruptible et reprend là
  où elle s'est arrêtée. Changer de modèle demande une réindexation.
- La similarité (cosinus sur vecteurs normalisés) est calculée localement :
  numpy est utilisé s'il est installé (python3-numpy), sinon un calcul en
  Python pur, plus lent mais suffisant pour quelques dizaines de milliers de
  messages.
"""

from __future__ import annotations

import heapq
import math
from array import array
from dataclasses import dataclass, field
from typing import Callable

from database.db_manager import Database
from services.ollama_client import OllamaClient, OllamaError

try:  # accélération facultative
    import numpy as _np
except ImportError:  # pragma: no cover - dépend de l'installation
    _np = None

BATCH = 32              # messages par requête d'embeddings
MAX_CHARS = 2000        # texte tronqué au-delà (les modèles ont une fenêtre limitée)
MIN_CHARS = 3

_ELIGIBLE = """FROM messages m WHERE m.kind = 'default' AND m.is_duplicate = 0
               AND length(trim(m.text)) >= ?"""


def _prefixes(model: str) -> tuple[str, str]:
    """Préfixes de tâche attendus par certains modèles (document, requête)."""
    m = model.lower()
    if "nomic" in m:
        return "search_document: ", "search_query: "
    if "e5" in m:
        return "passage: ", "query: "
    return "", ""


def _normalize(v: list[float]) -> array:
    norm = math.sqrt(sum(x * x for x in v)) or 1.0
    return array("f", (x / norm for x in v))


@dataclass
class IndexSummary:
    indexed: int = 0
    skipped: int = 0
    cancelled: bool = False
    errors: list[str] = field(default_factory=list)


class OllamaSemanticProvider:
    name = "Ollama (local)"

    def __init__(self, db: Database, client: OllamaClient, model: str, batch: int = BATCH) -> None:
        self.batch = max(1, int(batch or BATCH))
        self.db = db
        self.conn = db.conn
        self.client = client
        self.model = model
        self._cache: tuple[int, list[int], object] | None = None   # (nombre, pks, vecteurs)
        self._query_cache: tuple[str, array] | None = None

    # ------------------------------------------------------------------ #
    # État de l'index
    # ------------------------------------------------------------------ #
    def eligible_count(self) -> int:
        return self.conn.execute(f"SELECT COUNT(*) {_ELIGIBLE}", (MIN_CHARS,)).fetchone()[0]

    def indexed_count(self) -> int:
        return self.conn.execute(
            """SELECT COUNT(*) FROM message_embeddings e JOIN messages m ON m.id = e.message_pk
                WHERE e.model = ? AND m.is_duplicate = 0""", (self.model,)).fetchone()[0]

    def pending_count(self) -> int:
        return self.conn.execute(
            f"""SELECT COUNT(*) {_ELIGIBLE} AND NOT EXISTS (SELECT 1 FROM message_embeddings e
                WHERE e.message_pk = m.id AND e.model = ?)""", (MIN_CHARS, self.model)).fetchone()[0]

    def other_models(self) -> list[str]:
        return [r[0] for r in self.conn.execute(
            "SELECT DISTINCT model FROM message_embeddings WHERE model != ?", (self.model,))]

    def is_ready(self) -> bool:
        return bool(self.model) and self.indexed_count() > 0

    def clear(self, all_models: bool = False) -> None:
        with self.conn:
            if all_models:
                self.conn.execute("DELETE FROM message_embeddings")
            else:
                self.conn.execute("DELETE FROM message_embeddings WHERE model != ?", (self.model,))
        self._cache = None

    # ------------------------------------------------------------------ #
    # Indexation (incrémentale)
    # ------------------------------------------------------------------ #
    def index_pending(self, progress: Callable[[int, int], bool] | None = None,
                      archive_id: int | None = None) -> IndexSummary:
        """Calcule les embeddings manquants. progress(fait, total) -> False pour interrompre."""
        extra, params = "", [MIN_CHARS, self.model]
        if archive_id is not None:
            extra = " AND m.archive_id = ?"
            params.append(archive_id)
        rows = self.conn.execute(
            f"""SELECT m.id, m.text {_ELIGIBLE} AND NOT EXISTS (SELECT 1 FROM message_embeddings e
                WHERE e.message_pk = m.id AND e.model = ?){extra} ORDER BY m.id""", params).fetchall()
        doc_prefix, _ = _prefixes(self.model)
        summary = IndexSummary()
        total = len(rows)
        for start in range(0, total, self.batch):
            if progress and progress(start, total) is False:
                summary.cancelled = True
                break
            chunk = rows[start:start + self.batch]
            texts = [doc_prefix + (t or "")[:MAX_CHARS] for _, t in chunk]
            vectors = self.client.embed(self.model, texts)      # OllamaError remontée à l'appelant
            data = []
            for (pk, _), vec in zip(chunk, vectors):
                if not vec:
                    summary.skipped += 1
                    continue
                v = _normalize([float(x) for x in vec])
                data.append((pk, self.model, len(v), v.tobytes()))
            with self.conn:
                self.conn.executemany("INSERT OR REPLACE INTO message_embeddings VALUES (?, ?, ?, ?)", data)
            summary.indexed += len(data)
        if progress and not summary.cancelled:
            progress(total, total)
        self._cache = None
        return summary

    def index_archive(self, archive_id: int) -> int:
        return self.index_pending(archive_id=archive_id).indexed

    # ------------------------------------------------------------------ #
    # Recherche
    # ------------------------------------------------------------------ #
    def _vectors(self):
        n = self.indexed_count()
        if self._cache is not None and self._cache[0] == n:
            return self._cache[1], self._cache[2]
        pks: list[int] = []
        vecs: list[array] = []
        dim = None
        for pk, d, blob in self.conn.execute(
                """SELECT e.message_pk, e.dim, e.vector FROM message_embeddings e
                   JOIN messages m ON m.id = e.message_pk WHERE e.model = ? AND m.is_duplicate = 0""",
                (self.model,)):
            if dim is None:
                dim = d
            if d != dim:
                continue
            v = array("f")
            v.frombytes(blob)
            pks.append(pk)
            vecs.append(v)
        data = _np.array(vecs, dtype=_np.float32) if (_np is not None and vecs) else vecs
        self._cache = (n, pks, data)
        return pks, data

    def search(self, text: str, limit: int) -> list[tuple[int, float]]:
        """[(messages.id, similarité)] par similarité décroissante."""
        if not text.strip():
            return []
        _, query_prefix = _prefixes(self.model)
        key = text.strip()
        if self._query_cache and self._query_cache[0] == key:      # pages suivantes : pas de nouvel appel
            q = self._query_cache[1]
        else:
            q = _normalize([float(x) for x in self.client.embed(self.model, [query_prefix + key])[0]])
            self._query_cache = (key, q)
        pks, data = self._vectors()
        if not pks:
            return []
        if _np is not None:
            qv = _np.frombuffer(q.tobytes(), dtype=_np.float32)
            if data.shape[1] != qv.shape[0]:
                raise OllamaError("L'index a été calculé avec un autre modèle : réindexez les messages.")
            scores = data @ qv
            k = min(limit, len(pks))
            top = _np.argpartition(-scores, k - 1)[:k]
            ranked = sorted(top.tolist(), key=lambda i: -float(scores[i]))
            return [(pks[i], float(scores[i])) for i in ranked]
        if len(data[0]) != len(q):
            raise OllamaError("L'index a été calculé avec un autre modèle : réindexez les messages.")
        scored = ((sum(a * b for a, b in zip(v, q)), pk) for pk, v in zip(pks, data))
        return [(pk, s) for s, pk in heapq.nlargest(limit, scored)]


def provider_status(p: OllamaSemanticProvider) -> str:
    done, total = p.indexed_count(), p.eligible_count()
    pct = f" ({100 * done // total} %)" if total else ""
    return f"{done:,} / {total:,} messages indexés{pct}".replace(",", " ")
