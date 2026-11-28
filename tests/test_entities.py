"""Liens, adresses e-mail, numéros de téléphone et documents (données fictives)."""

from __future__ import annotations

import pytest

from services import entities as ent
from tests.conftest import msg, page


def test_extract_and_normalize():
    text = ("Voir https://www.Exemple.org/carte/ et www.exemple.org/carte, écris à Lea.Martin@exemple.fr "
            "ou appelle le 06 12 34 56 78 (ou +33 6 12 34 56 78), bureau : 01.23.45.67.89. "
            "Pas un numéro : 2025-07-09 ni 12345. Lien (https://fr.wikipedia.org/wiki/Sienne_(Italie)).")
    found = ent.extract(text)
    by_kind: dict[str, list] = {}
    for k, v, n in found:
        by_kind.setdefault(k, []).append((v, n))
    urls = dict((n, v) for v, n in by_kind[ent.URL])
    assert set(urls) == {"exemple.org/carte", "fr.wikipedia.org/wiki/Sienne_(Italie)"}
    assert [n for _, n in by_kind[ent.EMAIL]] == ["lea.martin@exemple.fr"]
    assert sorted(n for _, n in by_kind[ent.PHONE]) == ["0123456789", "0612345678"]
    assert ent.format_phone("0612345678") == "06 12 34 56 78"
    assert ent.normalize_phone("+44 20 7946 0958") == "+442079460958"
    assert ent.extract("rien ici", ["https://exemple.org/a/"]) == [(ent.URL, "https://exemple.org/a/",
                                                                     "exemple.org/a")]


@pytest.fixture
def lib(synthetic_lib, tmp_path):
    from importer.import_manager import import_path
    db, repo, convs = synthetic_lib
    c = tmp_path / "exports" / "ExportContacts"
    (c / "files").mkdir(parents=True)
    (c / "files" / "devis.pdf").write_bytes(b"%PDF fictif")
    doc = ('<div class="media_wrap clearfix"><a class="media clearfix pull_left block_link media_file" '
           'href="files/devis.pdf"><div class="fill pull_left"></div><div class="body">'
           '<div class="title bold">devis.pdf</div><div class="status details">11 B</div></div></a></div>')
    (c / "messages.html").write_text(page(
        msg(1, '<div class="text">Mon numéro : 06 12 34 56 78, mail lea@exemple.fr</div>', sender="Léa",
            title="01.08.2025 10:00:00 UTC+02:00")
        + msg(2, '<div class="text">Le plan : <a href="https://exemple.org/carte">ici</a> et +33 6 12 34 56 78'
                 '</div>', sender="Marc", title="02.08.2025 10:00:00 UTC+02:00")
        + msg(3, doc, sender="Léa", title="03.08.2025 10:00:00 UTC+02:00"),
        name="Contacts"))
    repo.save_import(import_path(c), c)
    return db, repo, {cv.name: cv for cv in repo.list_conversations()}


def test_service_scan_groups_occurrences_and_documents(lib):
    db, repo, convs = lib
    svc = ent.EntityService(db)
    assert svc.pending_count() > 0
    steps = []
    svc.ensure_scanned(lambda i, n: steps.append((i, n)) or True)
    assert svc.pending_count() == 0 and steps[-1][0] == steps[-1][1]
    assert svc.ensure_scanned() == 0                                    # incrémental
    urls = svc.groups(ent.URL)
    carte = next(g for g in urls if g.normalized == "exemple.org/carte")
    assert carte.count == 2 and carte.domain == "exemple.org"
    assert carte.conversations == ["Contacts", "Voyage en Italie"]
    phones = svc.groups(ent.PHONE)
    assert [(g.display, g.count) for g in phones] == [("06 12 34 56 78", 2)]   # deux écritures, un numéro
    occ = svc.occurrences(ent.PHONE, "0612345678")
    assert [o.sender for o in occ] == ["Léa", "Marc"] and occ[1].value.startswith("+33")
    contacts = convs["Contacts"].id
    assert svc.counts(contacts) == {ent.URL: 1, ent.EMAIL: 1, ent.PHONE: 1}
    assert svc.groups(ent.URL, date_from="2025-08-02", date_to="2025-08-02")[0].count == 1
    assert svc.groups(ent.EMAIL, search="exemple")[0].normalized == "lea@exemple.fr"
    docs = svc.documents()
    assert [d.name for d in docs] == ["devis.pdf"]
    assert repo.resolve_path(docs[0].archive_id, docs[0].source_file, docs[0].file_path).is_file()
    # Suppression d'une archive : relevés nettoyés en cascade
    arch = next(a for a in repo.list_archives() if a.name == "ExportContacts")
    repo.delete_archive(arch.id)
    assert svc.groups(ent.PHONE) == [] and svc.pending_count() == 0


def test_entities_window(qapp, lib, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from ui.entities_window import EntitiesWindow
    db, repo, convs = lib
    w = EntitiesWindow(db.path, [(c.id, c.name) for c in convs.values()])
    import time
    deadline = time.monotonic() + 20
    while w._thread is not None and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert w.tabs.tabText(0) == "Liens (1)" and w.tabs.tabText(2) == "Numéros (1)"
    tree = w.trees[ent.URL]
    top = tree.topLevelItem(0)
    assert top.text(0) == "https://exemple.org/carte" and top.text(2) == "2"
    top.setExpanded(True)
    assert top.childCount() == 2
    got = []
    w.go_to.connect(lambda c, s: got.append((c, s)))
    w._activate(top.child(0), 0)
    assert got and got[0][0] in {c.id for c in convs.values()}
    w.tabs.setCurrentIndex(3)
    assert w.trees["doc"].topLevelItem(0).text(0) == "devis.pdf"
    out = tmp_path / "docs.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(out), "")))
    w.export_csv()
    assert "devis.pdf" in out.read_text(encoding="utf-8-sig")
    w.search.setText("zzz")
    w.refresh()
    assert w.trees["doc"].topLevelItemCount() == 0
    w.close()
