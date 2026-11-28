"""Import des exports Telegram Desktop au format JSON (données fictives)."""

from __future__ import annotations

import json

import pytest

from database.db_manager import Database
from database.repositories import LibraryRepository
from database.search_engine import SearchEngine, SearchQuery
from importer.import_manager import import_path
from importer.models import MediaType, MessageKind
from importer.telegram_json_parser import JsonExportError, find_json_export, parse_json_export
from tests.conftest import build_synthetic_exports


def chat_json(name="Voyage en Italie", extra=()):
    msgs = [
        {"id": 1, "type": "message", "date": "2025-05-12T09:00:00", "date_unixtime": "1747033200",
         "from": "Léa", "from_id": "user1", "text": "On part en Italie en juillet ?",
         "text_entities": [{"type": "plain", "text": "On part en Italie en juillet ?"}]},
        {"id": 2, "type": "message", "date": "2025-05-12T09:05:00", "date_unixtime": "1747033500",
         "from": "Marc", "from_id": "user2", "reply_to_message_id": 1,
         "text": ["Oui, je regarde les ", {"type": "bold", "text": "trains"}, " pour Florence"],
         "text_entities": [{"type": "plain", "text": "Oui, je regarde les "}, {"type": "bold", "text": "trains"},
                           {"type": "plain", "text": " pour Florence"}]},
        {"id": 3, "type": "message", "date": "2025-05-12T09:10:00", "date_unixtime": "1747033800",
         "from": "Léa", "from_id": "user1", "text": "Le train de nuit est parfait",
         "text_entities": [{"type": "plain", "text": "Le train de nuit est parfait"}],
         "edited": "2025-05-12T09:11:00", "reactions": [{"type": "emoji", "count": 2, "emoji": "👍",
                                                          "recent": [{"from": "Marc"}, {"from": "Camille"}]}]},
        {"id": 50, "type": "service", "date": "2025-07-07T08:00:00", "date_unixtime": "1751868000",
         "actor": "Camille", "action": "pin_message", "message_id": 3, "text": ""},
        {"id": 6, "type": "message", "date": "2025-07-07T08:12:30", "date_unixtime": "1751868750",
         "from": "Camille", "from_id": "user3", "photo": "photos/florence.jpg", "width": 800, "height": 600,
         "text": "Premier matin à Florence", "text_entities": [{"type": "plain", "text": "Premier matin à Florence"}]},
        {"id": 10, "type": "message", "date": "2025-07-09T15:00:00", "date_unixtime": "1752066000",
         "from": "Marc", "from_id": "user2", "file": "voice_messages/audio_1.ogg", "media_type": "voice_message",
         "mime_type": "audio/ogg", "duration_seconds": 4, "text": "", "text_entities": []},
        {"id": 11, "type": "message", "date": "2025-07-09T15:01:00", "date_unixtime": "1752066060",
         "from": "Marc", "from_id": "user2", "file": "(File not included. Change data exporting settings to download.)",
         "media_type": "video_file", "duration_seconds": 75, "text": "La vidéo", "file_name": "film.mp4",
         "text_entities": [{"type": "plain", "text": "La vidéo"}]},
        {"id": 12, "type": "message", "date": "2025-07-09T16:00:00", "date_unixtime": "1752069600",
         "from": "Léa", "from_id": "user1",
         "text": ["Le plan : ", {"type": "text_link", "text": "ici", "href": "https://exemple.org/carte"},
                  " et ", {"type": "link", "text": "javascript:alert(1)"}],
         "text_entities": [{"type": "plain", "text": "Le plan : "},
                           {"type": "text_link", "text": "ici", "href": "https://exemple.org/carte"},
                           {"type": "plain", "text": " et <b>non</b> "},
                           {"type": "text_link", "text": "piège", "href": "javascript:alert(1)"}],
         "location_information": {"latitude": 43.77, "longitude": 11.25}},
        *extra,
    ]
    return {"name": name, "type": "private_group", "id": 4242, "messages": msgs}


@pytest.fixture
def json_export(tmp_path):
    d = tmp_path / "ExportJSON"
    (d / "photos").mkdir(parents=True)
    (d / "voice_messages").mkdir()
    (d / "photos" / "florence.jpg").write_bytes(b"\x89PNG fictive")
    (d / "voice_messages" / "audio_1.ogg").write_bytes(b"OggS")
    (d / "result.json").write_text(json.dumps(chat_json(), ensure_ascii=False), encoding="utf-8")
    return d


def test_parse_single_chat(json_export):
    assert find_json_export(json_export) == (json_export / "result.json").resolve()
    convs, anomalies, count = parse_json_export(json_export / "result.json", json_export)
    assert count == 8 and not [a for a in anomalies if a.severity == "erreur"]
    conv = convs[0]
    assert conv.name == "Voyage en Italie"
    kinds = [m.kind for m in conv.messages]
    assert kinds.count(MessageKind.DATE_SEPARATOR) == 3          # 12/05, 07/07, 09/07
    by_id = {m.message_id: m for m in conv.messages if m.kind is not MessageKind.DATE_SEPARATOR}
    m1, m2, m3 = by_id[1], by_id[2], by_id[3]
    assert m1.date.isoformat() == "2025-05-12T09:00:00+02:00" and m1.timezone == "UTC+02:00"
    assert m1.sender_initials == "L" and m1.sender_userpic_class.startswith("userpic")
    assert m2.reply_to_message_id == 1 and m2.text == "Oui, je regarde les trains pour Florence"
    assert "<strong>trains</strong>" in m2.html and not m2.is_joined
    assert m3.edited_raw.startswith("modifié le") and m3.reactions[0].count == 2
    assert m3.reactions[0].users == ["Marc", "Camille"]
    pin = by_id[50]
    assert pin.kind is MessageKind.SERVICE and pin.reply_to_message_id == 3 and "épinglé" in pin.service_text
    photo = by_id[6].media[0]
    assert photo.media_type is MediaType.PHOTO and photo.file_path == "photos/florence.jpg"
    voice = by_id[10].media[0]
    assert voice.media_type is MediaType.VOICE and voice.duration_raw == "00:04"
    video = by_id[11].media[0]
    assert video.not_included and video.file_path is None and video.title == "film.mp4"
    m12 = by_id[12]
    assert m12.links == ["https://exemple.org/carte"]
    assert "javascript" not in m12.html and "&lt;b&gt;non&lt;/b&gt;" in m12.html
    assert m12.media[0].media_type is MediaType.LOCATION and "43.77" in m12.media[0].description


def test_import_and_merge_with_html_export(tmp_path, json_export):
    a, _ = build_synthetic_exports(tmp_path / "exports")
    db = Database(tmp_path / "lib.sqlite")
    repo = LibraryRepository(db)
    repo.save_import(import_path(a), a)                       # export HTML du même groupe
    res = import_path(json_export)
    assert res.report.files_parsed == 1
    assert sum(1 for an in res.report.anomalies if an.code == "MISSING_FILE") == 0
    summary = repo.save_import(res, json_export)
    # 1, 2, 3, 6 déjà présents via l'export HTML ; nouveaux : 50 (événement), 10, 11, 12
    assert summary.duplicates == 4 and summary.new_messages == 3
    conv = repo.list_conversations()[0]
    assert len(repo.list_conversations()) == 1 and sorted(conv.archives) == ["ExportJSON", "ExportVoyage"]
    rows = [r for r in repo.messages_after(conv.id, -1, 200) if r.kind != "date_separator"]
    ids = [r.message_id for r in rows]
    assert len(ids) == len(set(ids))                          # aucun doublon affiché
    dates = [r.date_local for r in rows if r.date_local and r.kind == "default"]
    from datetime import datetime
    assert dates == sorted(dates, key=datetime.fromisoformat)    # fusion chronologique des deux exports
    voice = next(r for r in rows if r.message_id == 10).media[0]
    assert voice.file_available and voice.abs_file.name == "audio_1.ogg"
    assert SearchEngine(db).search(SearchQuery("vidéo")).total >= 1
    db.close()


def test_full_account_export_and_errors(tmp_path):
    d = tmp_path / "Compte"
    d.mkdir()
    data = {"about": "export complet", "chats": {"list": [chat_json("Groupe A"), chat_json("Groupe B")]},
            "left_chats": {"list": [chat_json("Ancien groupe")]}}
    (d / "result.json").write_text(json.dumps(data), encoding="utf-8")
    res = import_path(d)
    assert sorted(c.name for c in res.conversations) == ["Ancien groupe", "Groupe A", "Groupe B"]
    assert res.report.conversations == 3
    bad = tmp_path / "x.json"
    bad.write_text("[1, 2]")
    with pytest.raises(JsonExportError):
        parse_json_export(bad, tmp_path)
    bad.write_text("{pas du json")
    with pytest.raises(JsonExportError):
        import_path(bad)
    # Un dossier contenant aussi des pages HTML reste lu comme export HTML
    (d / "messages.html").write_text("<html></html>")
    assert find_json_export(d) is None
