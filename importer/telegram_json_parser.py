"""Lecture des exports Telegram Desktop au format JSON (`result.json`).

Formats pris en charge :
- export d'une conversation : un objet avec "name", "type", "id", "messages" ;
- export complet du compte : un objet avec "chats": {"list": [...]} (et
  éventuellement "left_chats").

Le JSON est plus fiable que le HTML : identifiants, dates exactes
(`date_unixtime`, UTC), expéditeurs et entités de texte sont structurés. Les
messages produits sont identiques à ceux du parseur HTML (mêmes classes), si
bien qu'un même échange exporté en HTML puis en JSON est reconnu comme
doublon et fusionné. Les séparateurs de date, implicites dans le JSON, sont
recréés comme dans l'export HTML.

Le fichier JSON n'est jamais modifié.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

from .html_sanitizer import is_safe_href
from .models import Anomaly, Conversation, Media, MediaType, Message, MessageKind, Reaction
from .telegram_html_parser import make_conversation_id

NOT_INCLUDED = "(File not included"
JOIN_GAP = timedelta(minutes=10)

MEDIA_TYPES = {
    "video_file": MediaType.VIDEO, "voice_message": MediaType.VOICE, "video_message": MediaType.VIDEO_MESSAGE,
    "animation": MediaType.ANIMATION, "sticker": MediaType.STICKER, "audio_file": MediaType.AUDIO,
}

SERVICE_ACTIONS = {
    "create_group": "a créé le groupe", "create_channel": "a créé le canal", "invite_members": "a ajouté",
    "remove_members": "a retiré", "join_group_by_link": "a rejoint le groupe via un lien",
    "edit_group_title": "a renommé le groupe en", "edit_group_photo": "a changé la photo du groupe",
    "delete_group_photo": "a supprimé la photo du groupe", "pin_message": "a épinglé un message",
    "phone_call": "Appel", "group_call": "Appel de groupe", "migrate_to_supergroup": "a converti le groupe",
    "migrate_from_group": "a converti le groupe", "clear_history": "a effacé l'historique",
    "score_in_game": "a marqué des points", "set_messages_ttl": "a modifié l'autodestruction des messages",
}


class JsonExportError(ValueError):
    pass


def find_json_export(path: Path) -> Path | None:
    """result.json (ou fichier .json donné) si `path` désigne un export JSON sans pages HTML."""
    path = Path(path).expanduser().resolve()
    if path.is_file():
        return path if path.suffix.lower() == ".json" else None
    if not path.is_dir():
        return None
    candidate = path / "result.json"
    if candidate.is_file() and not any(path.glob("messages*.html")) and not any(path.glob("chats/*/messages*.html")):
        return candidate
    return None


def _initials(name: str | None) -> str | None:
    if not name:
        return None
    words = [w for w in name.split() if w[:1].isalnum()]
    return "".join(w[0].upper() for w in words[:2]) or name[:1].upper()


def _userpic(from_id: str | None, name: str | None) -> str:
    key = (from_id or name or "").encode("utf-8")
    return f"userpic{int(hashlib.sha1(key).hexdigest(), 16) % 8 + 1}"


def _duration(seconds) -> str | None:
    try:
        s = int(seconds)
    except (TypeError, ValueError):
        return None
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def _date(m: dict) -> tuple[datetime | None, str | None, int | None]:
    """Date « aware » : instant exact (date_unixtime) et décalage déduit de la date locale exportée."""
    local = None
    try:
        local = datetime.fromisoformat(m["date"]) if m.get("date") else None
    except ValueError:
        local = None
    unix = m.get("date_unixtime")
    try:
        utc = datetime.fromtimestamp(int(unix), timezone.utc) if unix is not None else None
    except (TypeError, ValueError, OSError):
        utc = None
    if utc is None:
        return (local, None, None) if local else (None, None, None)
    if local is None:
        return utc, "UTC+00:00", 0
    offset = round((local - utc.replace(tzinfo=None)).total_seconds() / 900) * 15     # quarts d'heure
    tz = timezone(timedelta(minutes=offset))
    sign = "+" if offset >= 0 else "-"
    label = f"UTC{sign}{abs(offset) // 60:02d}:{abs(offset) % 60:02d}"
    return utc.astimezone(tz), label, offset


def _entities(m: dict) -> list[dict]:
    ents = m.get("text_entities")
    if isinstance(ents, list):
        return [e for e in ents if isinstance(e, dict)]
    text = m.get("text")
    if isinstance(text, str):
        return [{"type": "plain", "text": text}] if text else []
    out = []
    for part in text or []:
        out.append({"type": "plain", "text": part} if isinstance(part, str) else part)
    return out


def _render_text(ents: list[dict]) -> tuple[str, str, list[str]]:
    """(texte brut, HTML assaini par construction, liens)."""
    plain, html, links = [], [], []
    for e in ents:
        t = str(e.get("text", ""))
        kind = e.get("type", "plain")
        plain.append(t)
        safe = escape(t).replace("\n", "<br>")
        if kind in ("link", "text_link"):
            href = e.get("href") if kind == "text_link" else (t if "://" in t else "https://" + t)
            if href and is_safe_href(href):
                links.append(href)
                html.append(f'<a href="{escape(href)}">{safe}</a>')
                continue
        elif kind == "email" and is_safe_href("mailto:" + t):
            html.append(f'<a href="mailto:{escape(t)}">{safe}</a>')
            continue
        tag = {"bold": "strong", "italic": "em", "underline": "u", "strikethrough": "s", "code": "code",
               "pre": "pre", "blockquote": "blockquote", "spoiler": "span"}.get(kind)
        html.append(f"<{tag}>{safe}</{tag}>" if tag else safe)
    return "".join(plain), "".join(html), links


def _media(m: dict, msg: Message) -> list[Media]:
    out = []
    if m.get("photo"):
        p = str(m["photo"])
        excluded = p.startswith(NOT_INCLUDED)
        out.append(Media(MediaType.PHOTO, None if excluded else p, None, thumb_width=m.get("width"),
                         thumb_height=m.get("height"), not_included=excluded, css_class="json:photo"))
    if m.get("file") is not None or m.get("media_type"):
        f = str(m.get("file") or "")
        excluded = f.startswith(NOT_INCLUDED) or not f
        mtype = MEDIA_TYPES.get(m.get("media_type"), MediaType.FILE)
        title = m.get("file_name") or (Path(f).name if f and not excluded else None)
        if mtype is MediaType.AUDIO:
            title = " — ".join(x for x in (m.get("performer"), m.get("title")) if x) or title
        if mtype is MediaType.VOICE:
            title = "Voice message"
        thumb = m.get("thumbnail")
        if thumb and str(thumb).startswith(NOT_INCLUDED):
            thumb = None
        out.append(Media(mtype, None if excluded else f, thumb, _duration(m.get("duration_seconds")),
                         m.get("duration_seconds"), title, m.get("mime_type"), None, m.get("width"),
                         m.get("height"), excluded, f"json:{m.get('media_type') or 'file'}"))
    loc = m.get("location_information")
    if isinstance(loc, dict):
        out.append(Media(MediaType.LOCATION, title=m.get("place_name") or "Position",
                         description=f"{loc.get('latitude')}, {loc.get('longitude')}", css_class="json:location"))
    contact = m.get("contact_information")
    if isinstance(contact, dict):
        name = " ".join(x for x in (contact.get("first_name"), contact.get("last_name")) if x)
        out.append(Media(MediaType.CONTACT, title=name or "Contact", description=contact.get("phone_number"),
                         css_class="json:contact"))
    poll = m.get("poll")
    if isinstance(poll, dict):
        answers = ", ".join(str(a.get("text", "")) for a in poll.get("answers", []) if isinstance(a, dict))
        out.append(Media(MediaType.POLL, title=poll.get("question"), description=answers, css_class="json:poll"))
    return out


def _service_text(m: dict) -> str:
    actor = m.get("actor") or m.get("from") or ""
    action = m.get("action", "")
    label = SERVICE_ACTIONS.get(action, action.replace("_", " "))
    extra = ""
    if m.get("title"):
        extra = f" « {m['title']} »"
    elif m.get("members"):
        extra = " " + ", ".join(str(x) for x in m["members"] if x)
    elif m.get("duration_seconds"):
        extra = f" ({_duration(m['duration_seconds'])})"
    return " ".join(x for x in (actor, label) if x) + extra


def parse_chat(chat: dict, source_name: str, source_dir: Path) -> tuple[Conversation, list[Anomaly]]:
    name = chat.get("name") or ("Messages enregistrés" if chat.get("type") == "saved_messages"
                                else f"Conversation {chat.get('id', '')}".strip())
    conv = Conversation(make_conversation_id(name), name, str(source_dir), source_files=[source_name])
    anomalies: list[Anomaly] = []
    position = 0
    sep_count = 0
    current_day: date | None = None
    prev: Message | None = None
    for raw in chat.get("messages") or []:
        if not isinstance(raw, dict):
            continue
        dt, tz, off = _date(raw)
        day = dt.date() if dt else None
        if day is not None and day != current_day:            # séparateur de date, comme dans le HTML
            sep_count += 1
            conv.messages.append(Message(
                html_id=f"message-{sep_count}", message_id=-sep_count, conversation_id=conv.conversation_id,
                source_file=source_name, position=position, kind=MessageKind.DATE_SEPARATOR,
                separator_date=day, text=""))
            position += 1
            current_day = day
            prev = None
        try:
            mid = int(raw.get("id"))
        except (TypeError, ValueError):
            anomalies.append(Anomaly("BAD_MESSAGE_ID", f"Identifiant de message inattendu : {raw.get('id')!r}",
                                     source_file=source_name, severity="erreur"))
            continue
        is_service = raw.get("type") == "service"
        msg = Message(html_id=f"message{mid}", message_id=mid, conversation_id=conv.conversation_id,
                      source_file=source_name, position=position,
                      kind=MessageKind.SERVICE if is_service else MessageKind.DEFAULT)
        position += 1
        msg.date, msg.timezone, msg.utc_offset_minutes = dt, tz, off
        msg.date_raw = raw.get("date")
        if dt is None:
            anomalies.append(Anomaly("UNPARSED_DATE", f"Date illisible : {raw.get('date')!r}", msg.html_id,
                                     source_name))
        if raw.get("reply_to_message_id") is not None:
            try:
                msg.reply_to_message_id = int(raw["reply_to_message_id"])
            except (TypeError, ValueError):
                pass
        if is_service:
            msg.service_text = msg.text = _service_text(raw)
            if raw.get("action") == "pin_message" and raw.get("message_id") is not None:
                msg.reply_to_message_id = int(raw["message_id"])
            conv.messages.append(msg)
            prev = None
            continue
        msg.sender = raw.get("from") or raw.get("author") or None
        msg.sender_initials = _initials(msg.sender)
        msg.sender_userpic_class = _userpic(raw.get("from_id"), msg.sender)
        msg.is_joined = bool(prev is not None and prev.sender == msg.sender and prev.date and dt
                             and dt - prev.date <= JOIN_GAP and not raw.get("forwarded_from"))
        msg.text, msg.html, msg.links = _render_text(_entities(raw))
        if raw.get("edited"):
            msg.edited_raw = f"modifié le {str(raw['edited']).replace('T', ' ')}"
        msg.forwarded_from = raw.get("forwarded_from")
        msg.via_bot = raw.get("via_bot")
        msg.signature = raw.get("author") if raw.get("from") and raw.get("author") else None
        msg.media = _media(raw, msg)
        for r in raw.get("reactions") or []:
            if isinstance(r, dict):
                emoji = r.get("emoji") or r.get("document_id") or "?"
                users = [str(x.get("from")) for x in r.get("recent") or [] if isinstance(x, dict) and x.get("from")]
                msg.reactions.append(Reaction(str(emoji), int(r.get("count") or len(users) or 1), users,
                                              r.get("type") == "custom_emoji"))
        conv.messages.append(msg)
        prev = msg
    return conv, anomalies


def parse_json_export(json_path: Path, root: Path) -> tuple[list[Conversation], list[Anomaly], int]:
    """(conversations, anomalies, nombre de messages lus)."""
    json_path = Path(json_path)
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise JsonExportError(f"Fichier JSON illisible : {exc}") from exc
    if not isinstance(data, dict):
        raise JsonExportError("Ce fichier JSON n'est pas un export Telegram.")
    if isinstance(data.get("messages"), list):
        chats = [data]
    else:
        chats = []
        for key in ("chats", "left_chats"):
            block = data.get(key)
            if isinstance(block, dict) and isinstance(block.get("list"), list):
                chats += [c for c in block["list"] if isinstance(c, dict)]
        if not chats and not isinstance(data.get("chats"), dict):
            raise JsonExportError("Ce fichier JSON n'est pas un export Telegram (ni « messages » ni « chats »).")
    rel = json_path.resolve().relative_to(Path(root).resolve()).as_posix()
    conversations, anomalies, count = [], [], 0
    by_id: dict[str, Conversation] = {}
    for chat in chats:
        conv, anoms = parse_chat(chat, rel, json_path.parent)
        anomalies += anoms
        count += sum(1 for m in conv.messages if m.kind is not MessageKind.DATE_SEPARATOR)
        if conv.conversation_id in by_id:            # même nom dans « chats » et « left_chats »
            anomalies.append(Anomaly("NAME_CHANGED", f"Deux conversations nommées « {conv.name} » : fusionnées",
                                     source_file=rel, severity="info"))
            existing = by_id[conv.conversation_id]
            known = {m.message_id for m in existing.messages}
            existing.messages += [m for m in conv.messages if m.message_id not in known]
            continue
        by_id[conv.conversation_id] = conv
        conversations.append(conv)
    return conversations, anomalies, count
