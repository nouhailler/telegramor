"""Dossier de preuve : contenu, empreintes vérifiables, contrôle des fichiers d'origine."""

from __future__ import annotations

import json
import subprocess
import zipfile

import pytest

from services import conversation_export as cx
from services import evidence
from tests.conftest import assert_private


def _extract(zip_path, dest):
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)
    return next(p for p in dest.iterdir() if p.is_dir())


def test_build_and_verify_evidence(qapp, synthetic_lib, tmp_path):
    db, repo, convs = synthetic_lib
    voyage = convs["Voyage en Italie"]
    from services.personal_data import PersonalData
    PersonalData(db).set_note(voyage.id, 6, "NOTE PRIVEE A NE PAS DIVULGUER")
    msgs = cx.gather_conversation(repo, voyage.id, "2025-07-01", "2025-07-31")
    out = evidence.build_evidence(repo, msgs, tmp_path / "dossier.zip", "Voyage / juillet", "1.5",
                                  purpose="Essai", author="Personne fictive",
                                  conv_names={c.id: c.name for c in convs.values()})
    assert out.messages == 3 and out.pieces == 2 and out.pdf and not out.sources_changed
    assert out.sha256 == evidence.sha256_file(tmp_path / "dossier.zip")
    assert_private(tmp_path / "dossier.zip")
    folder = _extract(tmp_path / "dossier.zip", tmp_path / "x")
    names = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    assert {"messages.html", "rapport.pdf", "manifeste.json", "empreintes.sha256", "LISEZMOI.txt"} <= names
    assert sum(n.startswith("pieces/") for n in names) == 2
    man = json.loads((folder / "manifeste.json").read_text())
    m6 = next(e for e in man["messages"] if e["identifiant_telegram"] == 6)
    assert m6["date_brute_export"] == "07.07.2025 08:12:30 UTC+02:00" and m6["fichier_html"] == "messages.html"
    piece = m6["pieces"][0]
    original = tmp_path / "exports" / "ExportVoyage" / "photos" / "florence.jpg"
    assert piece["sha256"] == evidence.sha256_file(original) == evidence.sha256_file(folder / piece["copie"])
    assert (folder / piece["copie"]).stat().st_mtime == pytest.approx(original.stat().st_mtime, abs=1)
    assert man["fichiers_html_origine"][0]["etat"] == "inchangé depuis l'importation"
    assert man["objet"] == "Essai" and man["auteur"] == "Personne fictive"
    blob = "".join(p.read_text(errors="ignore") for p in folder.rglob("*") if p.suffix in (".html", ".json", ".txt"))
    assert "NOTE PRIVEE" not in blob                         # notes personnelles exclues
    assert evidence.verify_folder(folder) == []
    try:
        res = subprocess.run(["sha256sum", "-c", "empreintes.sha256"], cwd=folder, capture_output=True, text=True,
                             env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
        assert res.returncode == 0 and "OK" in res.stdout
    except FileNotFoundError:
        pass
    (folder / "messages.html").write_text("falsifié")
    assert evidence.verify_folder(folder) == ["modifié : messages.html"]


def test_evidence_detects_modified_source(synthetic_lib, tmp_path):
    db, repo, convs = synthetic_lib
    voyage = convs["Voyage en Italie"]
    src = tmp_path / "exports" / "ExportVoyage" / "messages.html"
    src.write_text(src.read_text() + "<!-- modifié après import -->")
    msgs = cx.gather_conversation(repo, voyage.id)[:2]
    out = evidence.build_evidence(repo, msgs, tmp_path / "d.zip", "Test", "1.5", include_pieces=False, pdf=False)
    assert out.sources_changed == ["messages.html"] and out.pieces == 0
    folder = _extract(tmp_path / "d.zip", tmp_path / "y")
    assert (folder / "rapport.html").is_file() and "MODIFIÉ" in (folder / "rapport.html").read_text()


def test_evidence_dialog(qapp, synthetic_lib, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    from services.personal_data import PersonalData
    from ui.evidence_dialog import EvidenceDialog
    db, repo, convs = synthetic_lib
    pd = PersonalData(db)
    pd.toggle_favorite(convs["Famille"].id, 1)
    dlg = EvidenceDialog(repo, pd, "1.5", [(c.id, c.name) for c in convs.values()], convs["Voyage en Italie"].id)
    assert "8 message" in dlg.count.text() or "message(s)" in dlg.count.text()
    dlg.source.setCurrentIndex(dlg.source.findData("fav:"))
    assert dlg.count.text().startswith("1 message")
    out = tmp_path / "fav.zip"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(out), "")))
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    dlg.build()
    assert out.is_file() and dlg.outcome.messages == 1
