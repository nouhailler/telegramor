"""Version 1.6 : filtres de la galerie, navigation par semaine, PDF paginé,
fixture de référence fictive. Données entièrement synthétiques."""

from __future__ import annotations

import os
import re
import subprocess
import time

import pytest

from services.personal_data import PersonalData
from tests.conftest import REFERENCE_HTML
from ui.timeline import neighbour_day


# --------------------------------------------------------------------------- #
# Fixture de référence
# --------------------------------------------------------------------------- #

def test_reference_fixture_is_published_and_fictitious():
    """La fixture de référence doit exister dans le dépôt (sinon des dizaines de
    tests ne s'exécuteraient pas en CI) et être marquée comme fictive."""
    assert REFERENCE_HTML.is_file()
    assert REFERENCE_HTML.parent.name == "synthetic"
    head = REFERENCE_HTML.read_text(encoding="utf-8")[:400]
    assert "ENTIÈREMENT FICTIVE" in head
    # suivie par git : jamais ignorée comme l'ancienne copie d'export réel
    root = REFERENCE_HTML.parents[3]
    if (root / ".git").exists():
        # safe.directory : en CI, le conteneur n'est pas propriétaire du dépôt cloné
        ignored = subprocess.run(["git", "-c", f"safe.directory={root}", "-C", str(root),
                                  "check-ignore", "-q", str(REFERENCE_HTML)], capture_output=True, text=True)
        assert ignored.returncode == 1, ignored.stderr     # 0 = ignoré, 1 = suivi, 128 = erreur


# --------------------------------------------------------------------------- #
# Galerie : nom de fichier, favoris, collection, fichiers introuvables
# --------------------------------------------------------------------------- #

def test_gallery_subsets_and_filename(synthetic_lib):
    db, repo, convs = synthetic_lib
    v, fam = convs["Voyage en Italie"].id, convs["Famille"].id
    pd = PersonalData(db)
    photos = ("photo",)
    assert repo.gallery_count(photos) == 4

    # nom de fichier (partie du chemin), insensible à la casse, motifs LIKE neutralisés
    assert {m.file_path for m in repo.gallery_page(photos, filename="FLORENCE")} == {
        "photos/florence.jpg", "photos/copie_florence.jpg"}
    assert repo.gallery_count(photos, filename="%") == 0
    assert repo.gallery_count(photos, filename="florenc_") == 0   # « _ » littéral, pas un joker
    assert repo.gallery_count(photos, filename="_") == 1          # seul « copie_florence » en contient un
    assert repo.gallery_count(photos, filename="   ") == 4        # vide = pas de filtre

    # favoris : un message de chaque conversation
    pd.set_favorite(v, 7)
    pd.set_favorite(fam, 2)
    assert {m.message_id for m in repo.gallery_page(photos, subset="favorites")} == {7, 2}
    assert repo.gallery_count(photos, subset="favorites", conversation_id=fam) == 1

    # collection : message entier (rang -1) ou média précis
    cid = pd.create_collection("Italie")
    pd.add_to_collection(cid, v, 6, 0)
    pd.add_to_collection(cid, fam, 2)
    pd.add_to_collection(cid, v, 1)                               # message sans média : sans effet ici
    assert {(m.conversation_id, m.message_id) for m in repo.gallery_page(photos, subset=f"collection:{cid}")} == {
        (v, 6), (fam, 2)}
    other = pd.create_collection("Vide")
    assert repo.gallery_count(photos, subset=f"collection:{other}") == 0

    # fichiers introuvables (d'après le dernier contrôle)
    missing = repo.gallery_page(photos, subset="missing")
    assert [m.file_path for m in missing] == ["photos/absente.jpg"]

    # combinaison avec « masquer les fichiers identiques » : la sous-requête
    # reprend les mêmes filtres, donc la copie favorite reste visible
    from services import media_dedup
    media_dedup.compute_hashes(db, repo)
    assert repo.gallery_count(photos, unique=True) == 3
    assert repo.gallery_count(photos, subset="favorites", unique=True) == 2
    assert repo.gallery_count(photos, subset=f"collection:{cid}", unique=True) == 1

    with pytest.raises(ValueError):
        repo.gallery_count(photos, subset="inconnu")


def test_links_subsets_and_url_filter(synthetic_lib):
    db, repo, convs = synthetic_lib
    v = convs["Voyage en Italie"].id
    pd = PersonalData(db)
    assert [r[0] for r in repo.all_links(url_contains="EXEMPLE.org")] == ["https://exemple.org/carte"]
    assert repo.all_links(url_contains="absent") == []
    assert repo.all_links(subset="favorites") == []
    pd.set_favorite(v, 8)
    assert len(repo.all_links(subset="favorites")) == 1
    cid = pd.create_collection("Liens")
    pd.add_to_collection(cid, v, 8)
    assert len(repo.all_links(subset=f"collection:{cid}")) == 1
    assert repo.all_links(subset="missing") == []                 # sans objet pour un lien


# --------------------------------------------------------------------------- #
# Navigation par semaine
# --------------------------------------------------------------------------- #

def test_neighbour_week():
    # 2024-01-01 est un lundi (semaine ISO 1)
    days = {"2024-01-02": 1, "2024-01-04": 3, "2024-01-10": 1, "2024-01-29": 2, "2024-01-31": 1}
    assert neighbour_day(days, "2024-01-02", 1, "week") == "2024-01-10"
    assert neighbour_day(days, "2024-01-10", 1, "week") == "2024-01-29"   # semaines vides sautées
    assert neighbour_day(days, "2024-01-31", 1, "week") is None
    # vers l'arrière : PREMIER jour actif de la semaine précédente active
    assert neighbour_day(days, "2024-01-10", -1, "week") == "2024-01-02"
    assert neighbour_day(days, "2024-01-31", -1, "week") == "2024-01-10"
    assert neighbour_day(days, "2024-01-04", -1, "week") is None
    # changement d'année ISO : 2024-12-30 appartient à la semaine 1 de 2025
    assert neighbour_day({"2024-12-27": 1, "2024-12-30": 1, "2025-01-03": 1}, "2024-12-27", 1, "week") == "2024-12-30"
    assert neighbour_day({"2024-12-27": 1, "2024-12-30": 1, "2025-01-03": 1}, "2025-01-03", -1, "week") == "2024-12-27"


# --------------------------------------------------------------------------- #
# PDF paginé
# --------------------------------------------------------------------------- #

def test_pdf_pagination_and_footer(tmp_path, qapp):
    from services.conversation_export import write_pdf
    html = "<html><body><h1>Essai</h1>" + "".join(
        f"<p><b>Alice</b><br>Message fictif {i} " + "texte " * 40 + "</p>" for i in range(200)) + "</body></html>"
    path = tmp_path / "long.pdf"
    pages = write_pdf(html, path, "Conversation fictive")
    data = path.read_bytes()
    assert data.startswith(b"%PDF") and pages > 3
    assert len(re.findall(rb"/Type\s*/Page[^s]", data)) == pages
    short = tmp_path / "court.pdf"
    assert write_pdf("<p>Un seul message</p>", short, "Court") == 1


# --------------------------------------------------------------------------- #
# Interface de la galerie
# --------------------------------------------------------------------------- #

def _pump(app, n: int = 10) -> None:
    from services.media_service import ThumbnailLoader
    for _ in range(n):
        app.processEvents()
        time.sleep(0.02)
        ThumbnailLoader.instance().wait()
    app.processEvents()


def test_gallery_window_filters(synthetic_lib, qapp):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from ui.gallery_window import GalleryWindow
    db, repo, convs = synthetic_lib
    v = convs["Voyage en Italie"].id
    pd = PersonalData(db)
    cid = pd.create_collection("Voyage")
    pd.add_to_collection(cid, v, 7, 0)
    g = GalleryWindow(repo)
    g.personal = pd
    g.show()
    _pump(qapp)
    assert g.model.total == 4
    labels = [g.subset.itemText(i) for i in range(g.subset.count())]
    assert labels[:3] == ["Tous les éléments", "Mes favoris", "Fichiers introuvables"]
    assert "Collection : Voyage" in labels

    g.subset.setCurrentIndex(g.subset.findData(f"collection:{cid}"))
    _pump(qapp)
    assert g.model.total == 1 and g.model.items[0].message_id == 7

    g.subset.setCurrentIndex(g.subset.findData("missing"))
    _pump(qapp)
    assert g.model.total == 1

    g.subset.setCurrentIndex(0)
    g.name_filter.setText("sienne")
    g._name_timer.timeout.emit()                    # sans attendre l'anti-rebond
    _pump(qapp)
    assert g.model.total == 1 and g.model.items[0].file_path == "photos/sienne.jpg"
    assert len(g.all_filtered()) == 1               # « Tout copier » respecte les filtres

    # une collection créée ailleurs apparaît après rafraîchissement, la sélection est conservée
    g.name_filter.clear()
    g.subset.setCurrentIndex(g.subset.findData("favorites"))
    pd.create_collection("Nouvelle")
    g.refresh_subsets()
    assert g.subset.currentData() == "favorites"
    assert g.subset.findText("Collection : Nouvelle") >= 0

    # collection affichée puis supprimée ailleurs : retour à « tous les éléments »
    gone = pd.create_collection("Éphémère")
    g.refresh_subsets()
    g.subset.setCurrentIndex(g.subset.findData(f"collection:{gone}"))
    _pump(qapp)
    assert g.model.total == 0
    pd.delete_collection(gone)
    g.refresh_subsets()
    _pump(qapp)
    assert g.subset.currentData() is None and g.model.total == 4

    g.tabs.setCurrentIndex(5)                       # onglet Liens : filtre d'adresse
    g.name_filter.setText("carte")
    g._name_timer.timeout.emit()
    g.subset.setCurrentIndex(0)
    _pump(qapp)
    assert g.table.topLevelItemCount() == 1
    g.close()
