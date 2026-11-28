"""Liens, adresses e-mail et numéros de téléphone partagés dans les conversations.

Relevés localement par expressions régulières (aucune IA, rien n'est
contacté) et mémorisés dans `message_entities`. Le relevé est incrémental :
seuls les messages pas encore analysés le sont (table message_entity_scan,
nettoyée automatiquement quand une archive est supprimée).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable
from urllib.parse import urlsplit, urlunsplit

from database.db_manager import Database

URL, EMAIL, PHONE = "url", "email", "phone"
KIND_LABELS = {URL: "Liens", EMAIL: "Adresses e-mail", PHONE: "Numéros de téléphone"}

_URL_RE = re.compile(r"""(?i)\b(?:https?://|www\.)[^\s<>"'«»]+""")
_EMAIL_RE = re.compile(r"(?i)(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b")
# Numéros français (06 12 34 56 78, 06.12.34.56.78, +33 6 12 34 56 78) et internationaux (+xx …)
_PHONE_RE = re.compile(r"(?<![\w+])(?:\+\d{1,3}[\s.\-]?(?:\(0\)[\s.\-]?)?\d{1,4}(?:[\s.\-]?\d{2,4}){2,5}"
                       r"|0[1-9](?:[\s.\-]?\d{2}){4})(?![\w])")
_TRAILING = ".,;:!?)]}'\"…»"
BATCH = 2000


def _clean_url(u: str) -> str:
    while u and u[-1] in _TRAILING:
        if u[-1] == ")" and u.count("(") >= u.count(")"):
            break
        u = u[:-1]
    return u


def normalize_url(u: str) -> str:
    full = u if re.match(r"(?i)https?://", u) else "http://" + u
    try:
        p = urlsplit(full)
    except ValueError:
        return u.lower()
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = p.path.rstrip("/")
    return urlunsplit(("", host, path, p.query, "")).lstrip("/")


def url_domain(normalized: str) -> str:
    return normalized.split("/", 1)[0]


def normalize_phone(p: str) -> str | None:
    digits = re.sub(r"\D", "", p.replace("(0)", ""))
    if p.strip().startswith("+"):
        if digits.startswith("33") and len(digits) == 11:
            return "0" + digits[2:]                     # +33 6… → 06…
        return "+" + digits if 8 <= len(digits) <= 15 else None
    return digits if len(digits) == 10 else None


def extract(text: str, links: list[str] | None = None) -> list[tuple[str, str, str]]:
    """[(type, valeur telle qu'écrite, forme normalisée)] sans doublon."""
    out: dict[tuple[str, str], str] = {}
    text = text or ""
    for raw in list(links or []) + _URL_RE.findall(text):
        u = _clean_url(raw.strip())
        if len(u) > 7 and not u.lower().startswith("mailto:"):
            out.setdefault((URL, normalize_url(u)), u)
    for e in _EMAIL_RE.findall(text):
        out.setdefault((EMAIL, e.lower()), e)
    text_wo_urls = _URL_RE.sub(" ", text)
    for m in _PHONE_RE.finditer(text_wo_urls):
        n = normalize_phone(m.group(0))
        if n:
            out.setdefault((PHONE, n), m.group(0).strip())
    return [(k, v, n) for (k, n), v in out.items()]


def format_phone(n: str) -> str:
    if len(n) == 10 and n.isdigit():
        return " ".join(n[i:i + 2] for i in range(0, 10, 2))
    return n


@dataclass
class EntityGroup:
    kind: str
    normalized: str
    value: str                      # une forme telle qu'écrite
    count: int
    first_date: str | None
    last_date: str | None
    conversations: list[str] = field(default_factory=list)

    @property
    def display(self) -> str:
        return format_phone(self.normalized) if self.kind == PHONE else self.value

    @property
    def domain(self) -> str:
        return url_domain(self.normalized) if self.kind == URL else ""


@dataclass
class Occurrence:
    pk: int
    conversation_id: str
    conversation_name: str
    seq: int
    date_local: str | None
    sender: str | None
    text: str
    value: str


@dataclass
class DocumentRow:
    media_id: int
    conversation_id: str
    conversation_name: str
    seq: int
    date_local: str | None
    sender: str | None
    name: str
    size: int | None
    archive_id: int
    source_file: str
    file_path: str | None
    not_included: bool


class EntityService:
    def __init__(self, db: Database) -> None:
        self.conn = db.conn

    def pending_count(self) -> int:
        return self.conn.execute(
            """SELECT COUNT(*) FROM messages m WHERE m.kind = 'default'
               AND NOT EXISTS (SELECT 1 FROM message_entity_scan s WHERE s.message_pk = m.id)""").fetchone()[0]

    def ensure_scanned(self, progress: Callable[[int, int], bool] | None = None) -> int:
        total = self.pending_count()
        done = 0
        while True:
            rows = self.conn.execute(
                """SELECT m.id, m.text FROM messages m WHERE m.kind = 'default'
                   AND NOT EXISTS (SELECT 1 FROM message_entity_scan s WHERE s.message_pk = m.id)
                   ORDER BY m.id LIMIT ?""", (BATCH,)).fetchall()
            if not rows:
                break
            if progress and progress(done, total) is False:
                break
            pks = [r[0] for r in rows]
            links: dict[int, list[str]] = {}
            for pk, url in self.conn.execute(
                    f"SELECT message_pk, url FROM links WHERE message_pk IN ({','.join('?' * len(pks))})", pks):
                links.setdefault(pk, []).append(url)
            data = []
            for pk, text in rows:
                data += [(pk, k, v, n) for k, v, n in extract(text, links.get(pk))]
            with self.conn:
                self.conn.executemany("INSERT INTO message_entities (message_pk, kind, value, normalized) "
                                      "VALUES (?, ?, ?, ?)", data)
                self.conn.executemany("INSERT OR IGNORE INTO message_entity_scan VALUES (?)", [(p,) for p in pks])
            done += len(rows)
        if progress:
            progress(total, total)
        return done

    @staticmethod
    def _filters(conversation_id, date_from, date_to) -> tuple[str, list]:
        where, params = ["m.is_duplicate = 0"], []
        for cond, val in (("m.conversation_id = ?", conversation_id), ("m.day >= ?", date_from),
                          ("m.day <= ?", date_to)):
            if val:
                where.append(cond)
                params.append(val)
        return " AND ".join(where), params

    def groups(self, kind: str, conversation_id: str | None = None, date_from: str | None = None,
               date_to: str | None = None, search: str = "", limit: int = 5000) -> list[EntityGroup]:
        where, params = self._filters(conversation_id, date_from, date_to)
        if search.strip():
            where += " AND (e.normalized LIKE ? OR e.value LIKE ?)"
            like = f"%{search.strip().lower()}%"
            params += [like, like]
        rows = self.conn.execute(
            f"""SELECT e.normalized, MIN(e.value), COUNT(DISTINCT m.id), MIN(m.date_local), MAX(m.date_local),
                       GROUP_CONCAT(DISTINCT c.name)
                FROM message_entities e JOIN messages m ON m.id = e.message_pk
                JOIN conversations c ON c.id = m.conversation_id
                WHERE e.kind = ? AND {where}
                GROUP BY e.normalized ORDER BY COUNT(DISTINCT m.id) DESC, MAX(m.date_local) DESC LIMIT ?""",
            (kind, *params, limit)).fetchall()
        return [EntityGroup(kind, r[0], r[1], r[2], r[3], r[4], sorted((r[5] or "").split(",")))
                for r in rows]

    def occurrences(self, kind: str, normalized: str, conversation_id: str | None = None,
                    date_from: str | None = None, date_to: str | None = None) -> list[Occurrence]:
        where, params = self._filters(conversation_id, date_from, date_to)
        return [Occurrence(*r) for r in self.conn.execute(
            f"""SELECT m.id, m.conversation_id, c.name, m.seq, m.date_local, m.sender, m.text, e.value
                FROM message_entities e JOIN messages m ON m.id = e.message_pk
                JOIN conversations c ON c.id = m.conversation_id
                WHERE e.kind = ? AND e.normalized = ? AND {where} ORDER BY m.date_utc""",
            (kind, normalized, *params))]

    def counts(self, conversation_id: str | None = None, date_from: str | None = None,
               date_to: str | None = None) -> dict[str, int]:
        where, params = self._filters(conversation_id, date_from, date_to)
        out = {k: 0 for k in KIND_LABELS}
        for k, n in self.conn.execute(
                f"""SELECT e.kind, COUNT(DISTINCT e.normalized) FROM message_entities e
                    JOIN messages m ON m.id = e.message_pk WHERE {where} GROUP BY e.kind""", params):
            out[k] = n
        return out

    def documents(self, conversation_id: str | None = None, date_from: str | None = None,
                  date_to: str | None = None, search: str = "", limit: int = 5000) -> list[DocumentRow]:
        where, params = self._filters(conversation_id, date_from, date_to)
        if search.strip():
            where += " AND (md.title LIKE ? OR md.file_path LIKE ?)"
            like = f"%{search.strip()}%"
            params += [like, like]
        rows = self.conn.execute(
            f"""SELECT md.id, m.conversation_id, c.name, m.seq, m.date_local, m.sender,
                       COALESCE(md.title, md.file_path, 'Fichier'), md.file_size, m.archive_id, m.source_file,
                       md.file_path, md.not_included
                FROM medias md JOIN messages m ON m.id = md.message_pk
                JOIN conversations c ON c.id = m.conversation_id
                WHERE md.media_type = 'file' AND {where} ORDER BY m.date_utc DESC LIMIT ?""",
            (*params, limit)).fetchall()
        return [DocumentRow(r[0], r[1], r[2], r[3], r[4], r[5], r[6].rsplit("/", 1)[-1], r[7], r[8], r[9], r[10],
                            bool(r[11])) for r in rows]
