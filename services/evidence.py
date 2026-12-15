"""Dossier de preuve : export d'une sélection de messages avec empreintes.

Le dossier (archive ZIP) contient :
- `messages.html`          : les messages, lisibles dans un navigateur ;
- `rapport.pdf`            : rapport de constitution (si l'impression PDF de Qt est disponible),
                             sinon `rapport.html` ;
- `pieces/`                : copies exactes (octet pour octet, date de modification
                             d'origine conservée) des fichiers joints ;
- `manifeste.json`         : pour chaque message, sa provenance (archive, fichier HTML
                             d'origine, identifiant Telegram, date brute telle
                             qu'exportée) et l'empreinte SHA-256 de son texte ; pour
                             chaque pièce, l'empreinte du fichier d'origine et celle
                             de la copie ; pour chaque fichier HTML d'origine,
                             l'empreinte mesurée maintenant et celle relevée à
                             l'importation (contrôle d'intégrité) ;
- `empreintes.sha256`      : empreintes de tous les fichiers du dossier,
                             vérifiables avec « sha256sum -c empreintes.sha256 » ;
- `LISEZMOI.txt`           : mode d'emploi et limites.

Ce dossier atteste de ce que contenait l'export Telegram au moment de sa
constitution et permet de détecter toute modification ultérieure. Ce n'est
pas un horodatage certifié ni une signature électronique : pour une valeur
probante renforcée, faites horodater l'empreinte du ZIP par un tiers de
confiance ou constater par un commissaire de justice.

Les exports d'origine ne sont jamais modifiés. Les notes personnelles ne sont
jamais incluses.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Callable

from database.models import MessageRow
from database.repositories import LibraryRepository
from services import conversation_export as cx
from services.media_export import safe_name


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


@dataclass
class EvidenceOutcome:
    path: Path
    sha256: str = ""
    messages: int = 0
    pieces: int = 0
    pieces_missing: int = 0
    sources_changed: list[str] = field(default_factory=list)   # fichiers HTML modifiés depuis l'import
    sources_missing: list[str] = field(default_factory=list)
    pdf: bool = False


def build_evidence(repo: LibraryRepository, messages: list[MessageRow], destination: Path, title: str,
                   app_version: str, purpose: str = "", author: str = "",
                   conv_names: dict[str, str] | None = None, include_pieces: bool = True,
                   pdf: bool = True, tmp_base: str | None = None,
                   progress: Callable[[int, int, str], bool] | None = None) -> EvidenceOutcome:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    conn = repo.conn
    now = datetime.now().astimezone()
    out = EvidenceOutcome(destination, messages=len(messages))
    names = conv_names or {}
    with tempfile.TemporaryDirectory(prefix="telegramor-preuve-", dir=tmp_base) as tmp:
        root = Path(tmp) / "dossier"
        pieces_dir = root / "pieces"
        pieces_dir.mkdir(parents=True)
        manifest_msgs = []
        media_map: dict[int, Path] = {}
        sources: dict[tuple[int, str], dict] = {}
        total = len(messages)
        n_piece = 0
        for i, m in enumerate(messages):
            if progress and progress(i, total, "messages") is False:
                raise InterruptedError("Constitution du dossier interrompue.")
            r = conn.execute(
                """SELECT m.archive_id, a.name, a.root_path, m.source_file, m.html_id, m.date_raw, m.date_utc,
                          m.timezone FROM messages m JOIN archives a ON a.id = m.archive_id WHERE m.id = ?""",
                (m.pk,)).fetchone()
            archive_id, archive_name, root_path, source_file, html_id, date_raw, date_utc, tz = r
            key = (archive_id, source_file)
            if key not in sources:
                src_path = Path(root_path) / source_file
                rec = conn.execute("SELECT sha256 FROM archive_files WHERE archive_id = ? AND rel_path = ?",
                                   key).fetchone()
                now_sha = sha256_file(src_path) if src_path.is_file() else None
                status = ("absent" if now_sha is None else
                          "inchangé depuis l'importation" if rec and rec[0] == now_sha else
                          "MODIFIÉ depuis l'importation" if rec else "non relevé à l'importation")
                sources[key] = {"archive": archive_name, "fichier": source_file, "chemin": str(src_path),
                                "sha256_actuel": now_sha, "sha256_importation": rec[0] if rec else None,
                                "etat": status}
                if now_sha is None:
                    out.sources_missing.append(source_file)
                elif rec and rec[0] != now_sha:
                    out.sources_changed.append(source_file)
            entry = {
                "conversation": names.get(m.conversation_id, m.conversation_id),
                "conversation_id": m.conversation_id, "identifiant_telegram": m.message_id,
                "ancre_html": html_id, "archive": archive_name, "fichier_html": source_file,
                "date_brute_export": date_raw, "date_locale": m.date_local, "date_utc": date_utc,
                "fuseau": tz, "expediteur": m.sender, "modifie": m.edited_raw, "transfere_de": m.forwarded_from,
                "texte": m.text or m.service_text or "", "sha256_texte": sha256_text(m.text or m.service_text or ""),
                "pieces": [],
            }
            for md in m.media:
                piece = {"type": md.media_type, "chemin_export": md.file_path, "titre": md.title}
                if include_pieces and md.file_available:
                    n_piece += 1
                    target = pieces_dir / f"{n_piece:04d}_{safe_name(Path(md.abs_file).name)}"
                    before = sha256_file(md.abs_file)
                    shutil.copy2(md.abs_file, target)          # octet pour octet, date d'origine conservée
                    after = sha256_file(target)
                    if before != after:
                        raise OSError(f"Copie infidèle de {md.abs_file}")
                    st = os.stat(md.abs_file)
                    piece.update({"copie": f"pieces/{target.name}", "taille": st.st_size, "sha256": before,
                                  "date_modification_origine": datetime.fromtimestamp(st.st_mtime).astimezone()
                                  .isoformat(timespec="seconds")})
                    media_map[md.id] = target
                    out.pieces += 1
                else:
                    piece["etat"] = "non inclus" if md.not_included else (
                        "fichier absent de l'export" if not md.file_available else "non copié (option)")
                    if not md.file_available:
                        out.pieces_missing += 1
                entry["pieces"].append(piece)
            manifest_msgs.append(entry)

        html = cx.to_html(messages, title, media_map, root, conv_names=names)
        (root / "messages.html").write_text(html, encoding="utf-8", newline="\n")
        manifest = {
            "format": "telegramor-dossier-de-preuve", "version": 1, "titre": title,
            "constitue_le": now.isoformat(timespec="seconds"), "logiciel": f"Telegramor {app_version}",
            "systeme": f"{platform.system()} {platform.release()}", "objet": purpose, "auteur": author,
            "messages": manifest_msgs, "fichiers_html_origine": list(sources.values()),
            "avertissement": "Notes personnelles Telegramor exclues. Exports d'origine non modifiés.",
        }
        (root / "manifeste.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8", newline="\n")
        report = _report_html(manifest, out)
        out.pdf = False
        if pdf:
            try:
                cx.write_pdf(report, root / "rapport.pdf", f"Rapport — {title}")
                out.pdf = (root / "rapport.pdf").stat().st_size > 0
            except Exception:
                out.pdf = False
        if not out.pdf:
            (root / "rapport.pdf").unlink(missing_ok=True)
            (root / "rapport.html").write_text(report, encoding="utf-8", newline="\n")
        (root / "LISEZMOI.txt").write_text(_README.format(title=title, date=now.strftime("%d/%m/%Y %H:%M")),
                                           encoding="utf-8", newline="\n")
        files = sorted(p for p in root.rglob("*") if p.is_file())
        (root / "empreintes.sha256").write_text(
            "".join(f"{sha256_file(p)}  {p.relative_to(root).as_posix()}\n" for p in files), encoding="utf-8", newline="\n")

        partial = destination.with_name(destination.name + ".partiel")
        fd = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as raw, zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED) as z:
            for p in sorted(root.rglob("*")):
                if p.is_file():
                    z.write(p, (Path(safe_name(title)) / p.relative_to(root)).as_posix())
        os.replace(partial, destination)
    out.sha256 = sha256_file(destination)
    return out


def verify_folder(folder: Path) -> list[str]:
    """Contrôle les empreintes d'un dossier extrait ; liste des problèmes (vide si tout est conforme)."""
    folder = Path(folder)
    problems = []
    for line in (folder / "empreintes.sha256").read_text(encoding="utf-8").splitlines():
        digest, _, rel = line.partition("  ")
        p = folder / rel
        if not p.is_file():
            problems.append(f"absent : {rel}")
        elif sha256_file(p) != digest:
            problems.append(f"modifié : {rel}")
    return problems


def _report_html(manifest: dict, out: EvidenceOutcome) -> str:
    msgs = manifest["messages"]
    rows = []
    for e in msgs:
        pieces = "<br>".join(f"{escape(p.get('copie') or p.get('chemin_export') or '')}"
                             f"{' — SHA-256 ' + p['sha256'] if p.get('sha256') else ' — ' + escape(p.get('etat', ''))}"
                             for p in e["pieces"])
        rows.append(f"<tr><td>{escape(e['date_brute_export'] or e['date_locale'] or '')}</td>"
                    f"<td>{escape(e['expediteur'] or '—')}</td><td>{escape(e['conversation'])}<br>"
                    f"<small>{escape(e['fichier_html'])} #{escape(e['ancre_html'])}</small></td>"
                    f"<td>{escape((e['texte'] or '')[:300])}<br><small>SHA-256 texte : {e['sha256_texte']}</small>"
                    f"{'<br><small>' + pieces + '</small>' if pieces else ''}</td></tr>")
    srcs = "".join(f"<tr><td>{escape(s['archive'])}</td><td>{escape(s['fichier'])}</td>"
                   f"<td><small>{s['sha256_actuel'] or '—'}</small></td><td>{escape(s['etat'])}</td></tr>"
                   for s in manifest["fichiers_html_origine"])
    warn = ""
    if out.sources_changed or out.sources_missing:
        warn = ("<p style='color:#c9463f'><b>Attention :</b> des fichiers de l'export ont été modifiés ou sont "
                "absents depuis leur importation (voir le tableau des fichiers d'origine).</p>")
    return (
        "<html><head><meta charset='utf-8'><style>body{font-family:sans-serif;font-size:9pt;color:#202b3c}"
        "td,th{border:1px solid #d5dce6;padding:4px;vertical-align:top}table{border-collapse:collapse;width:100%}"
        "small{color:#5b6678}</style></head><body>"
        f"<h1>Dossier de preuve — {escape(manifest['titre'])}</h1>"
        f"<p>Constitué le {escape(manifest['constitue_le'])} avec {escape(manifest['logiciel'])} "
        f"({escape(manifest['systeme'])}).</p>"
        + (f"<p><b>Objet :</b> {escape(manifest['objet'])}</p>" if manifest['objet'] else "")
        + (f"<p><b>Constitué par :</b> {escape(manifest['auteur'])}</p>" if manifest['auteur'] else "")
        + f"<p>{len(msgs)} message(s), {out.pieces} pièce(s) jointe(s) copiée(s) à l'identique"
        + (f", {out.pieces_missing} absente(s) de l'export" if out.pieces_missing else "") + ".</p>"
        + warn
        + "<h2>Fichiers d'origine de l'export</h2><table><tr><th>Archive</th><th>Fichier</th><th>SHA-256 actuel</th>"
        "<th>Contrôle</th></tr>" + srcs + "</table>"
        "<h2>Messages</h2><table><tr><th>Date (export)</th><th>Expéditeur</th><th>Provenance</th><th>Contenu</th>"
        "</tr>" + "".join(rows) + "</table>"
        "<p><small>Ce rapport décrit le contenu de l'export Telegram tel que lu par Telegramor. Il ne constitue ni "
        "un horodatage certifié ni une signature électronique. L'empreinte SHA-256 de l'archive ZIP, communiquée "
        "à sa création, permet de vérifier qu'elle n'a pas été modifiée depuis.</small></p></body></html>")


_README = """DOSSIER DE PREUVE — {title}
Constitué le {date} avec Telegramor (explorateur local d'archives Telegram).

Contenu
  messages.html       les messages, à ouvrir dans un navigateur
  rapport.pdf/.html   rapport de constitution (provenance, empreintes)
  pieces/             copies exactes des pièces jointes (date de modification d'origine conservée)
  manifeste.json      provenance détaillée de chaque message et de chaque pièce
  empreintes.sha256   empreintes SHA-256 de tous les fichiers de ce dossier

Vérifier l'intégrité (Linux, macOS) :
  sha256sum -c empreintes.sha256
Chaque ligne doit indiquer « OK » (« Réussi » sur un système en français).

Limites
  Ce dossier atteste de ce que contenait l'export Telegram lors de sa constitution et permet de détecter
  toute modification ultérieure. Ce n'est ni un horodatage certifié ni une signature électronique.
  Pour renforcer sa valeur probante : conservez l'empreinte SHA-256 de l'archive ZIP (indiquée à sa
  création), faites-la horodater par un tiers de confiance, ou faites constater le contenu par un
  commissaire de justice. Les notes personnelles Telegramor ne sont jamais incluses.
"""
