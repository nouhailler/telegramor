"""Mesure des performances de l'IA locale sur cet ordinateur.

But : savoir, sur la machine où Ollama tourne vraiment, combien de temps
prendra l'indexation complète et une réponse de l'assistant, puis ajuster les
réglages avancés (taille des lots, volume d'extraits, fenêtre de contexte).

La mesure n'écrit rien dans la bibliothèque : quelques messages sont lus et
envoyés au serveur Ollama configuré, comme lors d'une utilisation normale.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable

from database.db_manager import Database
from services.assistant import SYSTEM_PROMPT
from services.ollama_client import OllamaClient, OllamaError
from services.semantic_search import MAX_CHARS, MIN_CHARS, OllamaSemanticProvider, _prefixes

SAMPLE_CHAT_CHARS = 3000


@dataclass
class BenchmarkResult:
    server_version: str = ""
    embed_model: str = ""
    chat_model: str = ""
    batch: int = 0
    num_ctx: int = 0
    embed_first_seconds: float | None = None    # premier lot (inclut le chargement du modèle)
    embed_seconds: float | None = None          # lot suivant, modèle chargé
    embed_texts: int = 0
    embed_per_second: float | None = None
    pending: int = 0
    eligible: int = 0
    eta_seconds: float | None = None
    chat_seconds: float | None = None
    chat_load_seconds: float | None = None
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    tokens_per_second: float | None = None
    numpy: bool = False
    errors: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


def _duration(seconds: float | None) -> str:
    if seconds is None:
        return "—"
    s = int(round(seconds))
    if s < 60:
        return f"{max(s, 1)} s" if seconds >= 0.5 else f"{seconds:.1f} s".replace(".", ",")
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s // 3600} h {(s % 3600) // 60:02d} min"


def _num(v: float | None, digits: int = 1) -> str:
    return "—" if v is None else f"{v:.{digits}f}".replace(".", ",")


def _samples(db: Database, n: int) -> list[str]:
    rows = db.conn.execute(
        """SELECT text FROM messages WHERE kind = 'default' AND is_duplicate = 0 AND length(trim(text)) >= ?
           ORDER BY length(text) DESC LIMIT ?""", (MIN_CHARS, n * 4)).fetchall()
    texts = [r[0][:MAX_CHARS] for r in rows][::4][:n] or [r[0][:MAX_CHARS] for r in rows][:n]
    while len(texts) < n:                      # bibliothèque presque vide : textes neutres
        texts.append(f"Message d'essai numéro {len(texts) + 1} pour mesurer la vitesse d'indexation.")
    return texts


def run_benchmark(db: Database, client: OllamaClient, embed_model: str, chat_model: str, batch: int = 32,
                  num_ctx: int = 8192, progress: Callable[[str], None] | None = None) -> BenchmarkResult:
    try:
        import numpy  # noqa: F401
        has_numpy = True
    except ImportError:
        has_numpy = False
    r = BenchmarkResult(embed_model=embed_model, chat_model=chat_model, batch=batch, num_ctx=num_ctx,
                        numpy=has_numpy)
    say = progress or (lambda _m: None)
    say("Connexion au serveur Ollama…")
    try:
        r.server_version = client.version()
    except OllamaError as exc:
        r.errors.append(str(exc))
        _suggest(r)
        return r

    if embed_model:
        provider = OllamaSemanticProvider(db, client, embed_model, batch)
        r.pending, r.eligible = provider.pending_count(), provider.eligible_count()
        prefix, _ = _prefixes(embed_model)
        texts = [prefix + t for t in _samples(db, batch)]
        try:
            say("Embeddings : premier lot (chargement du modèle)…")
            t0 = time.perf_counter()
            client.embed(embed_model, texts)
            r.embed_first_seconds = time.perf_counter() - t0
            say("Embeddings : lot de mesure…")
            t0 = time.perf_counter()
            client.embed(embed_model, texts)
            r.embed_seconds = max(time.perf_counter() - t0, 1e-6)
            r.embed_texts = len(texts)
            r.embed_per_second = len(texts) / r.embed_seconds
            r.eta_seconds = r.pending / r.embed_per_second if r.pending else 0.0
        except OllamaError as exc:
            r.errors.append(f"Embeddings : {exc}")

    if chat_model:
        excerpts = "\n".join(f"[{i}] {t[:300]}" for i, t in enumerate(_samples(db, 12), 1))[:SAMPLE_CHAT_CHARS]
        prompt = (f"Extraits de messages :\n<extraits>\n{excerpts}\n</extraits>\n\n"
                  "Résume ces extraits en trois puces courtes, avec leurs citations [n].")
        try:
            say("Assistant : génération d'une réponse d'essai…")
            t0 = time.perf_counter()
            client.chat(chat_model, [{"role": "system", "content": SYSTEM_PROMPT},
                                     {"role": "user", "content": prompt}], num_ctx=num_ctx)
            r.chat_seconds = time.perf_counter() - t0
            st = client.last_stats
            if st.get("load_duration"):
                r.chat_load_seconds = st["load_duration"] / 1e9
            r.prompt_tokens = st.get("prompt_eval_count")
            r.output_tokens = st.get("eval_count")
            if st.get("eval_count") and st.get("eval_duration"):
                r.tokens_per_second = st["eval_count"] / (st["eval_duration"] / 1e9)
        except OllamaError as exc:
            r.errors.append(f"Assistant : {exc}")
    _suggest(r)
    return r


def _suggest(r: BenchmarkResult) -> None:
    out = r.suggestions
    if r.errors and not r.server_version:
        out.append("Lancez Ollama (« ollama serve ») puis recommencez la mesure.")
        return
    if r.embed_per_second is not None:
        if r.embed_per_second < 2:
            out.append("Indexation très lente : essayez un modèle d'embeddings plus léger (par exemple "
                       "« all-minilm ») ou lancez l'indexation la nuit — elle peut être interrompue et reprise.")
        elif r.eta_seconds and r.eta_seconds > 3600:
            out.append(f"L'indexation complète prendra environ {_duration(r.eta_seconds)} : lancez-la quand "
                       "l'ordinateur est libre ; elle reprend là où elle s'est arrêtée.")
        if r.embed_seconds and r.embed_seconds > 30 and r.batch > 8:
            out.append("Chaque lot dépasse 30 s : réduisez la taille des lots (par exemple 8 ou 16) pour "
                       "pouvoir interrompre l'indexation plus vite.")
        elif r.embed_seconds and r.embed_seconds < 1 and r.batch < 128:
            out.append("Les lots sont traités très vite : une taille de lot de 64 ou 128 peut accélérer "
                       "l'indexation.")
    if r.chat_seconds is not None:
        if r.chat_seconds > 120 or (r.tokens_per_second is not None and r.tokens_per_second < 3):
            out.append("Réponses lentes : choisissez un modèle plus petit (par exemple « qwen2.5:3b » ou "
                       "« llama3.2:3b »), ou réduisez le volume d'extraits envoyé au modèle.")
        elif r.tokens_per_second is not None and r.tokens_per_second > 25:
            out.append("Génération rapide : vous pouvez augmenter le volume d'extraits (plus de contexte, "
                       "réponses plus complètes) et la fenêtre de contexte (16 384).")
    if not r.numpy and r.eligible > 20000:
        out.append("Bibliothèque volumineuse : installez python3-numpy pour accélérer la recherche par le sens.")
    if not out and not r.errors:
        out.append("Les réglages actuels conviennent à cet ordinateur.")


def report_text(r: BenchmarkResult) -> str:
    lines = ["Mesure des performances de l'IA locale", "",
             f"Serveur Ollama : version {r.server_version or 'injoignable'}",
             f"Calcul de similarité : {'numpy (rapide)' if r.numpy else 'Python pur (installer python3-numpy)'}"]
    if r.embed_model:
        lines += ["", f"Recherche par le sens — modèle « {r.embed_model} », lots de {r.batch}",
                  f"  Premier lot (avec chargement du modèle) : {_duration(r.embed_first_seconds)}",
                  f"  Lot suivant : {_duration(r.embed_seconds)} pour {r.embed_texts} messages",
                  f"  Vitesse : {_num(r.embed_per_second)} messages/s",
                  f"  Messages à indexer : {r.pending} sur {r.eligible} — durée estimée : "
                  f"{_duration(r.eta_seconds)}"]
    if r.chat_model:
        lines += ["", f"Assistant — modèle « {r.chat_model} », fenêtre de contexte {r.num_ctx}",
                  f"  Réponse d'essai : {_duration(r.chat_seconds)}"
                  + (f" (dont chargement du modèle : {_duration(r.chat_load_seconds)})"
                     if r.chat_load_seconds and r.chat_load_seconds > 0.5 else ""),
                  f"  Jetons lus / produits : {r.prompt_tokens if r.prompt_tokens is not None else '—'} / "
                  f"{r.output_tokens if r.output_tokens is not None else '—'}",
                  f"  Vitesse de génération : {_num(r.tokens_per_second)} jetons/s"]
    if r.errors:
        lines += ["", "Erreurs :"] + [f"  • {e}" for e in r.errors]
    lines += ["", "Recommandations :"] + [f"  • {s}" for s in r.suggestions]
    return "\n".join(lines)
