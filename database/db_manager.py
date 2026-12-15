"""Connexion SQLite et migrations de schéma.

Le numéro de version du schéma est stocké dans `PRAGMA user_version`.
Chaque migration est une liste d'instructions SQL appliquées dans une
transaction ; pour faire évoluer le schéma, ajouter une entrée à MIGRATIONS
(ne jamais modifier une migration déjà publiée).
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

APP_DIR_NAME = "telegram-archive-explorer"
DB_FILE_NAME = "bibliotheque.sqlite"


def user_data_dir() -> Path:
    """Dossier des données de l'utilisateur : ~/.local/share (Linux, ou
    $XDG_DATA_HOME) ; %LOCALAPPDATA% sous Windows (données propres à ce poste,
    jamais synchronisées par le profil itinérant)."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_DIR_NAME
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / APP_DIR_NAME


def default_db_path() -> Path:
    """<dossier des données>/bibliotheque.sqlite (ou $TAE_DB), voir user_data_dir."""
    env = os.environ.get("TAE_DB")
    if env:
        return Path(env).expanduser()
    return user_data_dir() / DB_FILE_NAME


# Trigger d'indexation plein texte des nouveaux messages. Il est suspendu
# pendant les imports en masse (voir LibraryRepository.save_import).
FTS_INSERT_TRIGGER = """CREATE TRIGGER messages_ai AFTER INSERT ON messages BEGIN
            INSERT INTO messages_fts(rowid, text, sender) VALUES (new.id, new.text, new.sender);
        END"""

MIGRATIONS: list[list[str]] = [
    # --- v1 : schéma initial ------------------------------------------------
    [
        """CREATE TABLE archives (
            id              INTEGER PRIMARY KEY,
            source_path     TEXT NOT NULL UNIQUE,   -- chemin choisi à l'import (dossier ou fichier)
            root_path       TEXT NOT NULL,          -- racine pour résoudre les chemins relatifs
            name            TEXT NOT NULL,
            imported_at     TEXT NOT NULL,
            files_parsed    INTEGER NOT NULL DEFAULT 0,
            messages_count  INTEGER NOT NULL DEFAULT 0,
            media_count     INTEGER NOT NULL DEFAULT 0,
            first_date      TEXT,
            last_date       TEXT,
            report_json     TEXT
        )""",
        """CREATE TABLE conversations (
            id                   TEXT PRIMARY KEY,
            name                 TEXT NOT NULL,
            message_count        INTEGER NOT NULL DEFAULT 0,
            media_count          INTEGER NOT NULL DEFAULT 0,
            first_date           TEXT,
            last_date            TEXT,
            last_preview         TEXT,
            last_sender          TEXT
        )""",
        """CREATE TABLE conversation_sources (
            conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            archive_id      INTEGER NOT NULL REFERENCES archives(id) ON DELETE CASCADE,
            source_dir      TEXT NOT NULL,           -- relatif à archives.root_path
            source_files    TEXT NOT NULL,           -- JSON
            PRIMARY KEY (conversation_id, archive_id)
        )""",
        """CREATE TABLE participants (
            id              INTEGER PRIMARY KEY,
            conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            name            TEXT NOT NULL,
            message_count   INTEGER NOT NULL DEFAULT 0,
            initials        TEXT,
            userpic_class   TEXT,
            first_date      TEXT,
            last_date       TEXT,
            UNIQUE (conversation_id, name)
        )""",
        """CREATE TABLE messages (
            id                  INTEGER PRIMARY KEY,
            conversation_id     TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
            archive_id          INTEGER NOT NULL REFERENCES archives(id) ON DELETE CASCADE,
            seq                 INTEGER NOT NULL,     -- ordre d'affichage dans la conversation
            message_id          INTEGER NOT NULL,     -- identifiant Telegram
            html_id             TEXT NOT NULL,
            source_file         TEXT NOT NULL,        -- relatif à archives.root_path
            kind                TEXT NOT NULL,
            is_joined           INTEGER NOT NULL DEFAULT 0,
            sender              TEXT,
            sender_inherited    INTEGER NOT NULL DEFAULT 0,
            sender_initials     TEXT,
            sender_userpic      TEXT,
            date_local          TEXT,                 -- ISO 8601 avec décalage, tel qu'exporté
            date_utc            TEXT,                 -- ISO 8601 UTC (tri, filtres)
            day                 TEXT,                 -- AAAA-MM-JJ local (navigation)
            date_raw            TEXT,
            timezone            TEXT,
            utc_offset_minutes  INTEGER,
            edited_raw          TEXT,
            separator_date      TEXT,
            text                TEXT NOT NULL DEFAULT '',
            html                TEXT NOT NULL DEFAULT '',
            service_text        TEXT,
            reply_to_message_id INTEGER,
            reply_to_file       TEXT,
            reply_raw           TEXT,
            forwarded_from      TEXT,
            forwarded_date_raw  TEXT,
            via_bot             TEXT,
            signature           TEXT,
            has_media           INTEGER NOT NULL DEFAULT 0,
            has_link            INTEGER NOT NULL DEFAULT 0,
            warnings            TEXT,
            UNIQUE (archive_id, source_file, html_id)
        )""",
        "CREATE INDEX idx_messages_conv_seq ON messages(conversation_id, seq)",
        "CREATE INDEX idx_messages_conv_msgid ON messages(conversation_id, message_id)",
        "CREATE INDEX idx_messages_conv_day ON messages(conversation_id, day)",
        "CREATE INDEX idx_messages_date ON messages(date_utc)",
        "CREATE INDEX idx_messages_sender ON messages(sender)",
        """CREATE TABLE medias (
            id               INTEGER PRIMARY KEY,
            message_pk       INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            conversation_id  TEXT NOT NULL,
            ordinal          INTEGER NOT NULL,
            media_type       TEXT NOT NULL,
            file_path        TEXT,                    -- href brut (relatif au fichier HTML)
            thumbnail_path   TEXT,                    -- src brut
            duration_raw     TEXT,
            duration_seconds INTEGER,
            title            TEXT,
            description      TEXT,
            status           TEXT,
            thumb_width      INTEGER,
            thumb_height     INTEGER,
            not_included     INTEGER NOT NULL DEFAULT 0,
            css_class        TEXT,
            file_exists      INTEGER,
            thumbnail_exists INTEGER,
            file_size        INTEGER
        )""",
        "CREATE INDEX idx_medias_message ON medias(message_pk)",
        "CREATE INDEX idx_medias_conv_type ON medias(conversation_id, media_type)",
        """CREATE TABLE reactions (
            id              INTEGER PRIMARY KEY,
            message_pk      INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            emoji           TEXT NOT NULL,
            count           INTEGER NOT NULL,
            users           TEXT,                     -- JSON
            is_custom_emoji INTEGER NOT NULL DEFAULT 0,
            active          INTEGER NOT NULL DEFAULT 0
        )""",
        "CREATE INDEX idx_reactions_message ON reactions(message_pk)",
        """CREATE TABLE message_references (
            id                INTEGER PRIMARY KEY,
            message_pk        INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            ref_type          TEXT NOT NULL,          -- 'reply' | 'service_link'
            target_message_id INTEGER NOT NULL,
            target_file       TEXT
        )""",
        "CREATE INDEX idx_refs_message ON message_references(message_pk)",
        """CREATE TABLE links (
            id          INTEGER PRIMARY KEY,
            message_pk  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            url         TEXT NOT NULL
        )""",
        "CREATE INDEX idx_links_message ON links(message_pk)",
        # Recherche plein texte (exploitée à l'étape 3), synchronisée par triggers
        """CREATE VIRTUAL TABLE messages_fts USING fts5(
            text, sender, content='messages', content_rowid='id',
            tokenize='unicode61 remove_diacritics 2'
        )""",
        FTS_INSERT_TRIGGER,
        """CREATE TRIGGER messages_ad AFTER DELETE ON messages BEGIN
            INSERT INTO messages_fts(messages_fts, rowid, text, sender)
            VALUES ('delete', old.id, old.text, old.sender);
        END""",
        """CREATE TRIGGER messages_au AFTER UPDATE OF text, sender ON messages BEGIN
            INSERT INTO messages_fts(messages_fts, rowid, text, sender)
            VALUES ('delete', old.id, old.text, old.sender);
            INSERT INTO messages_fts(rowid, text, sender) VALUES (new.id, new.text, new.sender);
        END""",
    ],
    # --- v2 : bibliothèque multi-archives (étape 4) ---------------------------
    [
        # Doublons : un même message présent dans plusieurs archives est conservé
        # dans chacune, mais une seule copie (canonique) est affichée et recherchée.
        "ALTER TABLE messages ADD COLUMN is_duplicate INTEGER NOT NULL DEFAULT 0",
        # Ordre d'origine dans l'archive (seq devient l'ordre fusionné)
        "ALTER TABLE messages ADD COLUMN position INTEGER",
        "UPDATE messages SET position = seq",
        "CREATE INDEX idx_messages_conv_dup_seq ON messages(conversation_id, is_duplicate, seq)",
        "ALTER TABLE archives ADD COLUMN content_hash TEXT",
        """CREATE TABLE archive_files (
            archive_id  INTEGER NOT NULL REFERENCES archives(id) ON DELETE CASCADE,
            rel_path    TEXT NOT NULL,            -- fichier HTML, relatif à root_path
            size        INTEGER NOT NULL,
            sha256      TEXT NOT NULL,
            PRIMARY KEY (archive_id, rel_path)
        )""",
        # Autres noms sous lesquels une conversation a été exportée (renommage)
        """CREATE TABLE conversation_aliases (
            name            TEXT NOT NULL PRIMARY KEY,
            conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE
        )""",
    ],
    # --- v3 : données personnelles Telegramor et empreintes des médias -------
    # Les tables user_* contiennent ce que l'utilisateur crée dans Telegramor
    # (favoris, notes, collections, lecture, recherches). Elles sont liées aux
    # messages par la clé stable (conversation, identifiant Telegram) et SANS
    # clé étrangère vers messages : elles survivent à la réindexation ou à la
    # suppression puis réimportation d'une archive. Rien n'est jamais écrit
    # dans les exports Telegram.
    [
        """CREATE TABLE user_favorites (
            conversation_id TEXT NOT NULL,
            message_id      INTEGER NOT NULL,
            created_at      TEXT NOT NULL,
            PRIMARY KEY (conversation_id, message_id)
        )""",
        """CREATE TABLE user_notes (
            id              INTEGER PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            message_id      INTEGER NOT NULL,
            note            TEXT NOT NULL,
            created_at      TEXT NOT NULL,
            updated_at      TEXT NOT NULL,
            UNIQUE (conversation_id, message_id)
        )""",
        """CREATE VIRTUAL TABLE user_notes_fts USING fts5(
            note, content='user_notes', content_rowid='id',
            tokenize='unicode61 remove_diacritics 2'
        )""",
        """CREATE TRIGGER user_notes_ai AFTER INSERT ON user_notes BEGIN
            INSERT INTO user_notes_fts(rowid, note) VALUES (new.id, new.note);
        END""",
        """CREATE TRIGGER user_notes_ad AFTER DELETE ON user_notes BEGIN
            INSERT INTO user_notes_fts(user_notes_fts, rowid, note) VALUES ('delete', old.id, old.note);
        END""",
        """CREATE TRIGGER user_notes_au AFTER UPDATE OF note ON user_notes BEGIN
            INSERT INTO user_notes_fts(user_notes_fts, rowid, note) VALUES ('delete', old.id, old.note);
            INSERT INTO user_notes_fts(rowid, note) VALUES (new.id, new.note);
        END""",
        """CREATE TABLE user_collections (
            id          INTEGER PRIMARY KEY,
            name        TEXT NOT NULL UNIQUE,
            description TEXT NOT NULL DEFAULT '',
            created_at  TEXT NOT NULL
        )""",
        """CREATE TABLE user_collection_items (
            id              INTEGER PRIMARY KEY,
            collection_id   INTEGER NOT NULL REFERENCES user_collections(id) ON DELETE CASCADE,
            conversation_id TEXT NOT NULL,
            message_id      INTEGER NOT NULL,
            media_ordinal   INTEGER NOT NULL DEFAULT -1,   -- -1 : le message entier
            added_at        TEXT NOT NULL,
            UNIQUE (collection_id, conversation_id, message_id, media_ordinal)
        )""",
        "CREATE INDEX idx_user_items_message ON user_collection_items(conversation_id, message_id)",
        """CREATE TABLE user_read_markers (
            conversation_id TEXT PRIMARY KEY,
            message_id      INTEGER NOT NULL,             -- dernier message lu dans Telegramor
            updated_at      TEXT NOT NULL
        )""",
        """CREATE TABLE user_saved_searches (
            id          INTEGER PRIMARY KEY,
            name        TEXT NOT NULL UNIQUE,
            query_json  TEXT NOT NULL,
            created_at  TEXT NOT NULL
        )""",
        """CREATE TABLE user_search_history (
            id          INTEGER PRIMARY KEY,
            query_json  TEXT NOT NULL UNIQUE,
            used_at     TEXT NOT NULL
        )""",
        # Empreintes SHA-256 des fichiers médias (détection des doublons exacts).
        # media_hashes suit les lignes de medias ; file_hash_cache évite de relire
        # un fichier inchangé (même taille, même date) après une réindexation.
        """CREATE TABLE media_hashes (
            media_id    INTEGER PRIMARY KEY REFERENCES medias(id) ON DELETE CASCADE,
            sha256      TEXT NOT NULL,
            size        INTEGER NOT NULL
        )""",
        "CREATE INDEX idx_media_hashes_sha ON media_hashes(sha256)",
        """CREATE TABLE file_hash_cache (
            path        TEXT PRIMARY KEY,
            size        INTEGER NOT NULL,
            mtime_ns    INTEGER NOT NULL,
            sha256      TEXT NOT NULL
        )""",
    ],
    # --- v4 : recherche sémantique locale (Ollama, facultative) -------------
    # Un vecteur normalisé (float32) par message, calculé localement ; « model »
    # identifie le modèle d'embeddings : changer de modèle invalide l'index.
    [
        """CREATE TABLE message_embeddings (
            message_pk  INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
            model       TEXT NOT NULL,
            dim         INTEGER NOT NULL,
            vector      BLOB NOT NULL
        )""",
        "CREATE INDEX idx_embeddings_model ON message_embeddings(model)",
    ],
    # --- v5 : texte extrait des médias (OCR, transcription) et entités -------
    # Calculés localement et facultativement ; les fichiers d'origine ne sont
    # jamais modifiés. Une ligne par média traité (texte vide ou erreur
    # mémorisés pour ne pas recommencer à chaque fois).
    [
        """CREATE TABLE media_texts (
            media_id    INTEGER PRIMARY KEY REFERENCES medias(id) ON DELETE CASCADE,
            message_pk  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            source      TEXT NOT NULL,          -- 'ocr' | 'transcription'
            engine      TEXT NOT NULL,          -- moteur et modèle utilisés
            language    TEXT,
            text        TEXT NOT NULL DEFAULT '',
            error       TEXT,
            created_at  TEXT NOT NULL
        )""",
        "CREATE INDEX idx_media_texts_message ON media_texts(message_pk)",
        """CREATE VIRTUAL TABLE media_texts_fts USING fts5(
            text, content='media_texts', content_rowid='media_id',
            tokenize='unicode61 remove_diacritics 2'
        )""",
        """CREATE TRIGGER media_texts_ai AFTER INSERT ON media_texts BEGIN
            INSERT INTO media_texts_fts(rowid, text) VALUES (new.media_id, new.text);
        END""",
        """CREATE TRIGGER media_texts_ad AFTER DELETE ON media_texts BEGIN
            INSERT INTO media_texts_fts(media_texts_fts, rowid, text) VALUES ('delete', old.media_id, old.text);
        END""",
        """CREATE TRIGGER media_texts_au AFTER UPDATE OF text ON media_texts BEGIN
            INSERT INTO media_texts_fts(media_texts_fts, rowid, text) VALUES ('delete', old.media_id, old.text);
            INSERT INTO media_texts_fts(rowid, text) VALUES (new.media_id, new.text);
        END""",
        # Liens, adresses e-mail et numéros de téléphone relevés dans les messages
        """CREATE TABLE message_entities (
            id          INTEGER PRIMARY KEY,
            message_pk  INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            kind        TEXT NOT NULL,          -- 'url' | 'email' | 'phone'
            value       TEXT NOT NULL,          -- tel qu'écrit
            normalized  TEXT NOT NULL           -- forme de regroupement
        )""",
        "CREATE INDEX idx_entities_kind ON message_entities(kind, normalized)",
        "CREATE INDEX idx_entities_message ON message_entities(message_pk)",
        """CREATE TABLE message_entity_scan (
            message_pk  INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE
        )""",
    ],
]

SCHEMA_VERSION = len(MIGRATIONS)


class Database:
    """Connexion à la bibliothèque. Une instance par thread."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else default_db_path()
        if str(self.path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if str(self.path) != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.execute("PRAGMA synchronous = NORMAL")
        self.conn.execute("PRAGMA cache_size = -65536")     # 64 Mo : accélère la mise à jour des index
        self.conn.execute("PRAGMA temp_store = MEMORY")
        self.migrate()

    @property
    def version(self) -> int:
        return self.conn.execute("PRAGMA user_version").fetchone()[0]

    def migrate(self) -> None:
        current = self.version
        if current > SCHEMA_VERSION:
            raise RuntimeError(
                f"La bibliothèque utilise le schéma v{current}, plus récent que cette version "
                f"de l'application (v{SCHEMA_VERSION}).")
        for version in range(current, SCHEMA_VERSION):
            with self.conn:
                for stmt in MIGRATIONS[version]:
                    self.conn.execute(stmt)
                self.conn.execute(f"PRAGMA user_version = {version + 1}")

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
