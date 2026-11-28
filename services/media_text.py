"""Texte des médias, calculé sur cet ordinateur : OCR des images, transcription
des messages vocaux et des vidéos.

- OCR : Tesseract (paquets Debian tesseract-ocr et tesseract-ocr-fra), appelé
  en ligne de commande.
- Transcription : faster-whisper (module Python) ou whisper.cpp
  (exécutable « whisper-cli » et un fichier de modèle .bin) ; FFmpeg convertit
  l'audio pour whisper.cpp. Les fichiers audio temporaires sont écrits dans un
  répertoire privé en mémoire vive (voir services.vault.secure_dir).

Aucun service en ligne, aucun téléchargement automatique : faster-whisper ne
télécharge un modèle que si l'utilisateur l'a lui-même configuré ainsi ; par
défaut il est utilisé en mode hors ligne (modèles déjà présents).

Les fichiers d'origine ne sont jamais modifiés. Le résultat est enregistré
dans `media_texts` (cherchable en plein texte, affiché sous le média).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from database.db_manager import Database
from database.repositories import LibraryRepository

OCR = "ocr"
TRANSCRIPTION = "transcription"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff", ".gif"}
VOICE_TYPES = ("voice", "video_message")
VIDEO_TYPES = ("video",)
WHISPER_MODELS = ("tiny", "base", "small", "medium", "large-v3")
WHISPER_CPP_NAMES = ("whisper-cli", "whisper-cpp", "whisper")


class MediaTextError(Exception):
    pass


# --------------------------------------------------------------------------- #
# Moteurs
# --------------------------------------------------------------------------- #

class TesseractEngine:
    source = OCR

    def __init__(self, langs: str | None = None, binary: str | None = None) -> None:
        self.binary = binary or shutil.which("tesseract")
        self._langs = langs

    def available(self) -> bool:
        return bool(self.binary)

    def languages(self) -> list[str]:
        if not self.binary:
            return []
        try:
            out = subprocess.run([self.binary, "--list-langs"], capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return []
        lines = (out.stdout or out.stderr).splitlines()
        return [ln.strip() for ln in lines if ln.strip() and " " not in ln.strip() and not ln.endswith(":")]

    @property
    def langs(self) -> str:
        if self._langs is None:
            have = set(self.languages())
            wanted = [x for x in ("fra", "eng") if x in have]
            self._langs = "+".join(wanted) or (sorted(have - {"osd"})[0] if have - {"osd"} else "eng")
        return self._langs

    @property
    def label(self) -> str:
        return f"Tesseract ({self.langs})"

    def run(self, path: Path) -> str:
        if not self.binary:
            raise MediaTextError("Tesseract n'est pas installé (sudo apt install tesseract-ocr tesseract-ocr-fra).")
        try:
            out = subprocess.run([self.binary, str(path), "stdout", "-l", self.langs, "--psm", "3"],
                                 capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise MediaTextError("Délai dépassé pour cette image.") from exc
        except OSError as exc:
            raise MediaTextError(str(exc)) from exc
        if out.returncode != 0:
            raise MediaTextError((out.stderr or "Erreur de Tesseract").strip().splitlines()[-1][:200])
        return clean_ocr(out.stdout)


def clean_ocr(text: str) -> str:
    """Retire les lignes de bruit (symboles isolés) fréquentes dans les photos sans texte."""
    lines = []
    for ln in (text or "").splitlines():
        ln = " ".join(ln.split())
        letters = sum(c.isalnum() for c in ln)
        if len(ln) >= 2 and letters >= max(2, len(ln) // 2):
            lines.append(ln)
    return "\n".join(lines).strip()


def _secure_tmp() -> Path:
    from services.vault import secure_dir
    return secure_dir()[0]


class FasterWhisperEngine:
    source = TRANSCRIPTION

    def __init__(self, model: str = "small", language: str | None = "fr", allow_download: bool = False) -> None:
        self.model_name, self.language, self.allow_download = model, language, allow_download
        self._model = None

    @staticmethod
    def installed() -> bool:
        try:
            import faster_whisper  # noqa: F401
            return True
        except ImportError:
            return False

    def available(self) -> bool:
        return self.installed()

    @property
    def label(self) -> str:
        return f"faster-whisper {self.model_name}"

    def run(self, path: Path) -> str:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise MediaTextError("faster-whisper n'est pas installé.") from exc
        if self._model is None:
            try:
                self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8",
                                           local_files_only=not self.allow_download)
            except Exception as exc:
                raise MediaTextError(f"Modèle Whisper « {self.model_name} » introuvable sur cet ordinateur "
                                     f"({exc}). Installez-le, ou autorisez son téléchargement unique dans les "
                                     "réglages.") from exc
        segments, _info = self._model.transcribe(str(path), language=self.language or None, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()


class WhisperCppEngine:
    source = TRANSCRIPTION

    def __init__(self, model_path: str | Path | None, language: str | None = "fr", binary: str | None = None,
                 ffmpeg: str | None = None) -> None:
        self.model_path = Path(model_path) if model_path else None
        self.language = language
        self.binary = binary or next((shutil.which(n) for n in WHISPER_CPP_NAMES if shutil.which(n)), None)
        self.ffmpeg = ffmpeg or shutil.which("ffmpeg")

    def available(self) -> bool:
        return bool(self.binary and self.ffmpeg and self.model_path and self.model_path.is_file())

    @property
    def label(self) -> str:
        return f"whisper.cpp {self.model_path.name if self.model_path else ''}".strip()

    def run(self, path: Path) -> str:
        if not self.available():
            raise MediaTextError("whisper.cpp, FFmpeg ou le fichier de modèle est absent.")
        wav = _secure_tmp() / f"transcription-{os.getpid()}.wav"
        try:
            conv = subprocess.run([self.ffmpeg, "-nostdin", "-loglevel", "error", "-y", "-i", str(path),
                                   "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)],
                                  capture_output=True, text=True, timeout=600)
            if conv.returncode != 0:
                raise MediaTextError("Conversion audio impossible : "
                                     + (conv.stderr.strip().splitlines() or ["FFmpeg"])[-1][:200])
            cmd = [self.binary, "-m", str(self.model_path), "-f", str(wav), "-nt", "-np"]
            if self.language:
                cmd += ["-l", self.language]
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
            if out.returncode != 0:
                raise MediaTextError((out.stderr or "Erreur de whisper.cpp").strip().splitlines()[-1][:200])
            return " ".join(out.stdout.split()).strip()
        except subprocess.TimeoutExpired as exc:
            raise MediaTextError("Délai dépassé pour ce fichier.") from exc
        finally:
            wav.unlink(missing_ok=True)


def transcription_engine(settings) -> FasterWhisperEngine | WhisperCppEngine | None:
    """Moteur de transcription selon les réglages (None si aucun n'est utilisable)."""
    cpp_model = getattr(settings, "whisper_cpp_model", "") or ""
    if getattr(settings, "whisper_backend", "auto") in ("auto", "cpp") and cpp_model:
        e = WhisperCppEngine(cpp_model, getattr(settings, "whisper_language", "fr") or None)
        if e.available():
            return e
    if getattr(settings, "whisper_backend", "auto") in ("auto", "faster") and FasterWhisperEngine.installed():
        return FasterWhisperEngine(getattr(settings, "whisper_model", "small") or "small",
                                   getattr(settings, "whisper_language", "fr") or None,
                                   bool(getattr(settings, "whisper_allow_download", False)))
    return None


# --------------------------------------------------------------------------- #
# Traitement de la bibliothèque
# --------------------------------------------------------------------------- #

@dataclass
class MediaTextSummary:
    processed: int = 0
    with_text: int = 0
    errors: int = 0
    missing: int = 0
    cancelled: bool = False
    messages: list[str] = field(default_factory=list)


class MediaTextService:
    def __init__(self, db: Database, repo: LibraryRepository | None = None) -> None:
        self.db = db
        self.conn = db.conn
        self.repo = repo or LibraryRepository(db)

    @staticmethod
    def _types(source: str, include_video: bool) -> tuple[str, ...]:
        if source == OCR:
            return ("photo", "file")
        return VOICE_TYPES + (VIDEO_TYPES if include_video else ())

    def _candidates_sql(self, source: str, include_video: bool, conversation_id: str | None,
                        retry_errors: bool) -> tuple[str, list]:
        types = self._types(source, include_video)
        where = [f"md.media_type IN ({','.join('?' * len(types))})", "m.is_duplicate = 0", "md.not_included = 0",
                 "md.file_path IS NOT NULL"]
        params: list = list(types)
        if source == OCR:                      # fichiers : seulement les images
            exts = sorted(IMAGE_EXT)
            where.append("(md.media_type = 'photo' OR (" + " OR ".join("lower(md.file_path) LIKE ?" for _ in exts)
                         + "))")
            params += [f"%{e}" for e in exts]
        if conversation_id:
            where.append("m.conversation_id = ?")
            params.append(conversation_id)
        done = "SELECT 1 FROM media_texts t WHERE t.media_id = md.id AND t.source = ?"
        if retry_errors:
            done += " AND t.error IS NULL"
        where.append(f"NOT EXISTS ({done})")
        params.append(source)
        return " AND ".join(where), params

    def pending_count(self, source: str, include_video: bool = False, conversation_id: str | None = None,
                      retry_errors: bool = False) -> int:
        w, p = self._candidates_sql(source, include_video, conversation_id, retry_errors)
        return self.conn.execute(f"SELECT COUNT(*) FROM medias md JOIN messages m ON m.id = md.message_pk "
                                 f"WHERE {w}", p).fetchone()[0]

    def stats(self) -> dict[str, dict[str, int]]:
        out = {}
        for source in (OCR, TRANSCRIPTION):
            r = self.conn.execute(
                """SELECT COUNT(*), SUM(text != ''), SUM(error IS NOT NULL) FROM media_texts WHERE source = ?""",
                (source,)).fetchone()
            out[source] = {"done": r[0] or 0, "with_text": r[1] or 0, "errors": r[2] or 0}
        return out

    def process(self, engine, include_video: bool = False, conversation_id: str | None = None,
                retry_errors: bool = False, progress: Callable[[int, int], bool] | None = None,
                limit: int | None = None) -> MediaTextSummary:
        """Traite les médias en attente avec `engine` (TesseractEngine, FasterWhisperEngine…)."""
        source = engine.source
        w, p = self._candidates_sql(source, include_video, conversation_id, retry_errors)
        rows = self.conn.execute(
            f"""SELECT md.id, md.message_pk, m.archive_id, m.source_file, md.file_path
                FROM medias md JOIN messages m ON m.id = md.message_pk WHERE {w}
                ORDER BY m.date_utc DESC, md.id""" + (f" LIMIT {int(limit)}" if limit else ""), p).fetchall()
        summary = MediaTextSummary()
        total = len(rows)
        label = engine.label
        lang = getattr(engine, "langs", None) or getattr(engine, "language", None)
        for i, (media_id, message_pk, archive_id, source_file, rel) in enumerate(rows):
            if progress and progress(i, total) is False:
                summary.cancelled = True
                break
            path = self.repo.resolve_path(archive_id, source_file, rel)
            text, error = "", None
            if path is None or not path.is_file():
                summary.missing += 1
                error = "Fichier introuvable"
            else:
                try:
                    text = engine.run(path) or ""
                except MediaTextError as exc:
                    error = str(exc)
                    summary.errors += 1
                    if len(summary.messages) < 5:
                        summary.messages.append(f"{Path(rel).name} : {exc}")
            with self.conn:
                self.conn.execute("DELETE FROM media_texts WHERE media_id = ?", (media_id,))
                self.conn.execute(
                    "INSERT INTO media_texts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (media_id, message_pk, source, label, lang, text, error,
                     datetime.now().isoformat(timespec="seconds")))
            summary.processed += 1
            summary.with_text += bool(text)
        if progress and not summary.cancelled:
            progress(total, total)
        return summary

    def clear(self, source: str) -> int:
        with self.conn:
            return self.conn.execute("DELETE FROM media_texts WHERE source = ?", (source,)).rowcount

    def text_for_message(self, message_pk: int) -> str:
        return " ".join(r[0] for r in self.conn.execute(
            "SELECT text FROM media_texts WHERE message_pk = ? AND text != '' ORDER BY media_id", (message_pk,)))
