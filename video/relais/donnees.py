"""Exports Telegram ENTIÈREMENT FICTIFS pour le tutoriel vidéo (personnes, textes, images inventés)."""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPdfWriter, QPolygonF

MOI = "Camille Roy"
W, H = 1200, 800


# --------------------------------------------------------------------------- #
# Illustrations
# --------------------------------------------------------------------------- #

def _ciel(p: QPainter, haut: str, bas: str) -> None:
    g = QLinearGradient(0, 0, 0, H)
    g.setColorAt(0, QColor(haut))
    g.setColorAt(1, QColor(bas))
    p.fillRect(0, 0, W, H, g)


def _colline(p: QPainter, rnd: random.Random, y: float, amp: float, couleur: str) -> None:
    path = QPainterPath(QPointF(0, H))
    path.lineTo(0, y)
    x = 0
    while x < W:
        pas = rnd.randint(220, 380)
        path.cubicTo(x + pas * .35, y - rnd.uniform(.2, 1) * amp, x + pas * .65, y - rnd.uniform(.2, 1) * amp,
                     x + pas, y + rnd.uniform(-.2, .2) * amp)
        x += pas
    path.lineTo(x, H)
    p.fillPath(path, QColor(couleur))


def _cypres(p: QPainter, x: float, y: float, h: float, couleur: str) -> None:
    path = QPainterPath(QPointF(x, y))
    path.cubicTo(x - h * .16, y - h * .1, x - h * .12, y - h * .6, x, y - h)
    path.cubicTo(x + h * .12, y - h * .6, x + h * .16, y - h * .1, x, y)
    p.fillPath(path, QColor(couleur))


def _maison(p: QPainter, x, y, w, h, mur, toit) -> None:
    p.fillRect(QRectF(x, y - h, w, h), QColor(mur))
    p.setBrush(QColor(toit))
    p.drawPolygon(QPolygonF([QPointF(x - 12, y - h), QPointF(x + w / 2, y - h - w * .3), QPointF(x + w + 12, y - h)]))
    for i in range(int(w // 46)):
        for j in range(int(h // 70)):
            p.fillRect(QRectF(x + 16 + i * 44, y - h + 22 + j * 66, 20, 32), QColor("#5b4636"))


def illustration(path: Path, genre: str, graine: int) -> None:
    rnd = random.Random(graine)
    im = QImage(W, H, QImage.Format_RGB32)
    p = QPainter(im)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    soir = graine % 3 == 0
    _ciel(p, "#e8896b" if soir else "#7db7e6", "#fbe3b5" if soir else "#e9f4fb")
    p.setBrush(QColor("#fff3d0"))
    p.drawEllipse(QPointF(rnd.randint(200, 1000), rnd.randint(110, 240)), 52, 52)
    if genre == "collines":
        _colline(p, rnd, 470, 130, "#9fb88a")
        _colline(p, rnd, 570, 110, "#7a9c5e")
        _maison(p, rnd.randint(420, 640), 590, 150, 90, "#e8cfa4", "#b4583c")
        for _ in range(7):
            _cypres(p, rnd.randint(60, 1140), rnd.randint(600, 680), rnd.randint(130, 220), "#38563a")
        _colline(p, rnd, 700, 70, "#5c8046")
    elif genre == "ville":
        _colline(p, rnd, 480, 90, "#a9b7a0")
        x = 20
        while x < W - 60:
            w = rnd.choice([110, 140, 170])
            _maison(p, x, 660, w, rnd.randint(150, 300), rnd.choice(["#edd2a3", "#e3b98a", "#f2dfc0", "#d9a77c"]),
                    rnd.choice(["#b4583c", "#a34a33"]))
            x += w + 8
        p.setBrush(QColor("#b4583c"))
        p.drawChord(QRectF(480, 190, 260, 300), 0, 180 * 16)
        p.fillRect(QRectF(600, 150, 18, 60), QColor("#f2dfc0"))
        p.fillRect(0, 655, W, 145, QColor("#c9b79b"))
    elif genre == "mer":
        g = QLinearGradient(0, 440, 0, 720)
        g.setColorAt(0, QColor("#3d8fb8"))
        g.setColorAt(1, QColor("#7cc6d0"))
        p.fillRect(0, 440, W, 280, g)
        _colline(p, rnd, 690, 24, "#f0dcae")
        for _ in range(3):
            x, y = rnd.randint(150, 1000), rnd.randint(470, 560)
            p.setBrush(QColor("#ffffff"))
            p.drawPolygon(QPolygonF([QPointF(x, y), QPointF(x, y - 90), QPointF(x + 54, y - 8)]))
            p.fillRect(QRectF(x - 26, y, 84, 11), QColor("#8a4b32"))
    elif genre == "montagne":
        for k, c in ((0, "#8fa3b8"), (1, "#6d859c")):
            pts = [QPointF(0, H)]
            for i in range(8):
                pts.append(QPointF(i * 175, (330 + 110 * k) + (rnd.randint(-120, 20) if i % 2 else rnd.randint(60, 150))))
            p.setBrush(QColor(c))
            p.drawPolygon(QPolygonF(pts + [QPointF(W, H)]))
        _colline(p, rnd, 640, 80, "#5f8a58")
        for _ in range(11):
            _cypres(p, rnd.randint(40, 1160), rnd.randint(690, 780), rnd.randint(90, 160), "#2f5140")
    else:   # repas
        _ciel(p, "#caa27a", "#a97c55")
        p.setBrush(QColor("#fdfaf4"))
        p.drawEllipse(QPointF(600, 410), 290, 290)
        p.setBrush(QColor("#e9b44c" if graine % 2 else "#d9573f"))
        p.drawEllipse(QPointF(600, 410), 215, 215)
        for _ in range(16):
            p.setBrush(QColor(rnd.choice(["#4f8a3c", "#fff6df", "#c8392b"])))
            p.drawEllipse(QPointF(600 + rnd.randint(-140, 140), 410 + rnd.randint(-140, 140)), 22, 18)
    p.end()
    im.save(str(path), "JPG", 88)


def pdf(path: Path, titre: str) -> None:
    w = QPdfWriter(str(path))
    p = QPainter(w)
    p.drawText(600, 900, titre + " (document fictif)")
    p.end()


# --------------------------------------------------------------------------- #
# Conversations
# --------------------------------------------------------------------------- #

# Échanges neutres, réutilisables sans donner de doublons dans les recherches montrées
NEUTRES = [["Bonjour tout le monde !", "Salut !"], ["Vous êtes libres ce week-end ?", "Samedi oui, dimanche non."],
           ["Je vous rappelle ce soir.", "D'accord."], ["Quelqu'un a regardé le match ?", "Oui, quelle fin !"],
           ["Bonne nuit à tous.", "Bonne nuit !"], ["Il neige ici !", "Envoie un bonhomme de neige."],
           ["J'ai fini le livre que tu m'as prêté.", "Alors, ton avis ?", "Excellent, je te le rends vite."],
           ["Café demain matin ?", "Volontiers, vers 10 h.", "Je vous rejoins."],
           ["Merci pour hier soir.", "C'était un plaisir."], ["Bonne semaine !", "À toi aussi."],
           ["Je suis en retard de dix minutes.", "Pas de souci."], ["Vous avez vu ce ciel ce soir ?", "Superbe !"],
           ["J'ai testé une nouvelle recette de soupe.", "On veut goûter !"], ["Bien rentrés ?", "Oui, merci !"]]


class Chat:
    def __init__(self, root: Path, name: str, kind: str, cid: int, graine: int) -> None:
        self.root, self.name, self.kind, self.cid = root, name, kind, cid
        self.msgs: list[dict] = []
        self.rnd = random.Random(graine)

    def add(self, quand: str | datetime, qui: str, texte: str = "", photo: str | None = None,
            fichier: str | None = None, cite: int | None = None, lien: str | None = None,
            reaction: str | None = None) -> int:
        dt = datetime.fromisoformat(quand) if isinstance(quand, str) else quand
        mid = len(self.msgs) + 1
        ents: list = [{"type": "plain", "text": texte}] if texte else []
        if lien:
            ents += [{"type": "plain", "text": " "}, {"type": "link", "text": lien}]
        m: dict = {"id": mid, "type": "message", "date": dt.isoformat(timespec="seconds"),
                   "from": qui, "from_id": f"user{sum(map(ord, qui))}", "text": ents, "text_entities": ents}
        if photo:
            f = f"photos/photo_{mid}@{dt:%d-%m-%Y_%H-%M-%S}.jpg"
            (self.root / "photos").mkdir(parents=True, exist_ok=True)
            illustration(self.root / f, photo, self.cid * 100 + mid)
            m |= {"photo": f, "width": W, "height": H}
        if fichier:
            (self.root / "files").mkdir(parents=True, exist_ok=True)
            pdf(self.root / "files" / fichier, fichier)
            m |= {"file": f"files/{fichier}", "file_name": fichier, "mime_type": "application/pdf"}
        if cite:
            m["reply_to_message_id"] = cite
        if reaction:
            m["reactions"] = [{"type": "emoji", "count": 2, "emoji": reaction, "recent": []}]
        self.msgs.append(m)
        return mid

    def remplir(self, debut: str, fin: str, gens: list[str], phrases: list, densite: float) -> None:
        """Échanges courants entre deux dates ; les phrases vont par petits dialogues."""
        d, f = datetime.fromisoformat(debut), datetime.fromisoformat(fin)
        paquet = phrases[:]
        self.rnd.shuffle(paquet)
        while d < f:
            if self.rnd.random() < densite * (1.7 if d.weekday() >= 5 else 1):
                t = d.replace(hour=self.rnd.choices([8, 12, 13, 18, 19, 20, 21], [2, 3, 2, 4, 6, 8, 5])[0],
                              minute=self.rnd.randint(0, 50))
                if not paquet:
                    paquet = NEUTRES[:]
                    self.rnd.shuffle(paquet)
                dernier = None
                for ph in paquet.pop():
                    qui = self.rnd.choice([g for g in gens if g != dernier])
                    dernier = qui
                    t += timedelta(minutes=self.rnd.randint(1, 6))
                    self.add(t, qui, ph, reaction="👍" if self.rnd.random() < .08 else None)
            d += timedelta(days=1)

    def to_html(self) -> str:
        """Même conversation au format HTML de Telegram Desktop (séparateurs de jours compris)."""
        mois = ("January February March April May June July August September October November December").split()
        blocs, jour, prec = [], None, None
        for n, m in enumerate(self.msgs):
            dt = datetime.fromisoformat(m["date"])
            if dt.date() != jour:
                jour, prec = dt.date(), None
                blocs.append(f'<div class="message service" id="message-{n + 1}"><div class="body details">'
                             f'{dt.day} {mois[dt.month - 1]} {dt.year}</div></div>')
            suite = m["from"] == prec
            prec = m["from"]
            entete = "" if suite else (
                f'<div class="pull_left userpic_wrap"><div class="userpic userpic{len(prec) % 8 + 1}"><div class="initials">'
                f'{prec[0]}</div></div></div>')
            nom = "" if suite else f'<div class="from_name">{prec} </div>'
            image = (f'<div class="media_wrap clearfix"><a class="photo_wrap clearfix pull_left" href="{m["photo"]}">'
                     f'<img class="photo" src="{m["photo"]}" style="width: 260px; height: 173px"/></a></div>'
                     if "photo" in m else "")
            texte = "".join(e["text"] for e in m["text"])
            blocs.append(f'<div class="message default clearfix{" joined" if suite else ""}" id="message{m["id"]}">{entete}'
                         f'<div class="body"><div class="pull_right date details" title="{dt:%d.%m.%Y %H:%M:%S} UTC+02:00">'
                         f'{dt:%H:%M}</div>{nom}{image}<div class="text">{texte}</div></div></div>')
        return ('<!DOCTYPE html><html><head><meta charset="utf-8"/></head><body><div class="page_wrap">'
                f'<div class="page_header"><div class="content"><div class="text bold">{self.name}</div></div></div>'
                '<div class="page_body chat_page"><div class="history">' + "\n".join(blocs) + "</div></div></div></body></html>")

    def to_dict(self) -> dict:
        return {"name": self.name, "type": self.kind, "id": self.cid, "messages": self.msgs}


def _voyage(root: Path) -> Chat:
    c = Chat(root, "Voyage en Italie", "private_group", 11, 3)
    L, M, C, I = "Léa Martin", "Marc Dubois", MOI, "Inès Petit"
    g = [L, M, C, I]
    c.add("2025-01-11T10:02:00", L, "Et si on partait tous ensemble en Italie cet été ?")
    c.add("2025-01-11T10:06:00", M, "Excellente idée ! Florence et Sienne me font rêver.")
    c.add("2025-01-11T10:09:00", C, "Je suis partante. Plutôt début juillet pour moi.")
    c.add("2025-01-11T10:15:00", I, "Pareil, deuxième semaine de juillet.")
    c.remplir("2025-01-13", "2025-03-07", g, [
        ["On se fait un appel ce soir pour le voyage ?", "Oui, vers 20 h.", "Parfait pour moi."],
        ["J'ai trouvé un bon guide de la Toscane.", "Tu peux me le prêter ?", "Bien sûr."],
        ["Quel budget par personne ?", "Environ 700 euros tout compris.", "Ça me va."],
        ["Qui a déjà visité Sienne ?", "Moi, la place centrale est magnifique."],
        ["Il faut penser aux cartes d'identité.", "La mienne est à renouveler, je m'en occupe."],
        ["On loue une voiture sur place ?", "Seulement pour les collines, deux jours suffisent."],
    ], .2)
    c.add("2025-03-08T18:20:00", M, "J'ai comparé : le billet de train est moins cher que l'avion, et on arrive en centre-ville.")
    c.add("2025-03-08T18:24:00", L, "Va pour le train de nuit alors !", reaction="❤️")
    cite = c.add("2025-03-09T11:05:00", L, "Pour le logement, je propose l'appartement près du Ponte Vecchio : "
                 "deux chambres, une terrasse, annulation gratuite.", reaction="❤️")
    c.add("2025-03-09T11:12:00", I, "La terrasse, je valide !")
    c.remplir("2025-03-11", "2025-05-09", g, [
        ["Le musée des Offices se réserve longtemps à l'avance.", "Je prends quatre entrées pour le mardi."],
        ["J'ai commencé une liste pour les valises.", "N'oublie pas la crème solaire !"],
        ["Restaurant le premier soir : on réserve ?", "Oui, une trattoria dans l'Oltrarno."],
        ["Les horaires du train ont changé de dix minutes.", "Merci, je corrige le programme."],
        ["Qui prend l'appareil photo ?", "Moi, avec deux batteries."],
        ["On garde une journée sans programme ?", "Oui, pour flâner dans les collines."],
    ], .22)
    c.add("2025-05-10T09:30:00", M, "Voici les billets.", fichier="billets_train_florence.pdf")
    c.add("2025-05-10T09:41:00", I, "Le plan des musées :", lien="https://exemple.org/plan-musees-florence")
    # Vue d'ouverture du chapitre « Lire » : citation, puis photo
    c.add("2025-05-11T10:02:00", C, "J'ai confirmé la réservation de l'appartement ce matin.", cite=cite)
    c.add("2025-05-11T10:05:00", L, "Génial, merci Camille !", reaction="❤️")
    c.add("2025-05-11T10:11:00", M, "La vue depuis la terrasse, d'après l'annonce", photo="ville")
    c.add("2025-05-11T10:13:00", I, "Vivement juillet !")
    c.add("2025-05-12T19:02:00", C, "Le contrat de location, à garder.", fichier="contrat_location_appartement.pdf")
    c.remplir("2025-05-14", "2025-06-30", g, [
        ["Plus que quelques semaines !", "J'ai hâte."],
        ["La météo annonce 30 degrés.", "On visitera tôt le matin."],
        ["J'ai imprimé la réservation du musée.", "Parfait, je garde une copie sur moi."],
        ["On se retrouve où à la gare ?", "Devant le grand panneau, à 19 h.", "Noté."],
        ["J'ai appris à commander un café en italien.", "Essentiel !"],
        ["Pense à couper l'eau avant de partir.", "C'est sur ma liste."],
    ], .4)
    for q, qui, t, ph in (
        ("2025-07-07T08:12:00", C, "Premier matin à Florence", "ville"),
        ("2025-07-07T13:05:00", M, "Déjeuner sur la place", "repas"),
        ("2025-07-07T20:40:00", L, "Coucher de soleil sur les toits", "ville"),
        ("2025-07-08T09:55:00", I, "Les collines depuis la terrasse", "collines"),
        ("2025-07-09T11:20:00", L, "Route vers Sienne", "collines"),
        ("2025-07-09T12:50:00", C, "Pause pizza", "repas"),
        ("2025-07-10T10:30:00", M, "La vieille ville de Sienne", "ville"),
        ("2025-07-11T16:10:00", I, "Une journée à la mer", "mer"),
        ("2025-07-11T18:45:00", C, "Les voiliers du soir", "mer"),
        ("2025-07-12T17:30:00", L, "Dernière balade dans les cyprès", "collines")):
        c.add(q, qui, t, photo=ph, reaction="❤️" if ph != "repas" else None)
        c.add(datetime.fromisoformat(q) + timedelta(minutes=4), c.rnd.choice([x for x in g if x != qui]),
              c.rnd.choice(["Magnifique !", "Quelle lumière !", "On est bien ici.", "Souvenir inoubliable."]))
    c.add("2025-07-13T21:15:00", M, "Le programme de tout le voyage, pour mémoire.", fichier="programme_voyage_italie.pdf")
    c.add("2025-07-14T09:00:00", L, "Les photos sont triées, on prépare un album ?", lien="https://exemple.org/album-italie")
    c.add("2025-07-14T09:08:00", C, "Oui ! Merci à tous pour ce voyage.", reaction="❤️")
    return c


def _famille(root: Path) -> Chat:
    c = Chat(root, "Famille Roy", "private_group", 12, 8)
    g = [MOI, "Hugo Roy", "Nathalie Roy", "Paul Roy"]
    c.remplir("2024-09-01", "2025-09-20", g, [
        ["Repas dimanche à la maison ?", "Avec plaisir, j'apporte le dessert.", "Et moi le pain."],
        ["Quelqu'un a vu les clés du garage ?", "Dans l'entrée, sur le meuble."],
        ["Les tomates du jardin sont mûres.", "Je passe en chercher samedi !"],
        ["Bon anniversaire Hugo !", "Merci à tous !"],
        ["Le train de Paul arrive à 18 h 12.", "Je vais le chercher à la gare."],
        ["J'ai retrouvé la recette de la tarte de mamie.", "Tu peux la partager ?", "Ce soir, promis."],
        ["Rendez-vous chez le dentiste déplacé à jeudi.", "Merci de l'info."],
        ["On fête Noël chez qui cette année ?", "Chez nous, il y a la place."]], .3)
    for i, (q, t, ph) in enumerate((("2025-09-21T12:40:00", "Le repas du dimanche", "repas"),
                                    ("2025-09-21T16:10:00", "Promenade en famille", "montagne"))):
        c.add(q, g[i + 1], t, photo=ph)
    c.add("2025-09-22T18:05:00", "Nathalie Roy", "Merci d'être venus hier, c'était un beau dimanche.", reaction="❤️")
    c.add("2025-09-23T19:00:00", "Hugo Roy", "J'ai déposé le plat que vous aviez oublié.")
    c.add("2025-09-23T19:06:00", MOI, "Merci Hugo, je passe demain.")
    c.add("2025-09-24T08:15:00", "Paul Roy", "Réunion de famille le 12 octobre : pensez à réserver la date.")
    c.add("2025-09-24T08:30:00", "Nathalie Roy", "C'est noté dans le calendrier.")
    c.add("2025-09-24T12:20:00", "Hugo Roy", "Je m'occupe de la musique !")
    return c


def _jardin(root: Path) -> Chat:
    c = Chat(root, "Jardin partagé des Tilleuls", "private_group", 13, 5)
    g = [MOI, "Sofia Lambert", "Yanis Morel", "Odile Garnier"]
    c.remplir("2025-02-01", "2025-08-25", g, [
        ["Arrosage ce soir : qui est disponible ?", "Moi, vers 19 h.", "Je prends demain."],
        ["Les graines de courge sont arrivées.", "On sème samedi ?", "Oui, à 10 h."],
        ["La salle est confirmée pour la fête.", "Super, je préviens les voisins."],
        ["Il manque deux pelles dans la cabane.", "Je les rapporte demain, désolé."],
        ["Le compost est prêt à être étalé.", "J'amène la brouette."]], .24)
    c.add("2025-08-30T10:00:00", "Odile Garnier", "Le planning de septembre.", fichier="planning_arrosage_septembre.pdf")
    return c


def _randonnee(root: Path) -> Chat:
    c = Chat(root, "Randonnées du dimanche", "private_group", 14, 6)
    g = [MOI, "Marc Dubois", "Sofia Lambert"]
    c.remplir("2025-03-01", "2025-10-04", g, [
        ["Sortie dimanche au lac ?", "Partante !", "Je regarde la météo."],
        ["Prévoir deux litres d'eau.", "Et un coupe-vent."],
        ["Départ à 8 h au parking.", "J'apporte le café."]], .2)
    for q, t in (("2025-10-05T11:30:00", "Le sommet !"), ("2025-10-05T14:10:00", "Vue sur la vallée")):
        c.add(q, "Sofia Lambert", t, photo="montagne")
    return c


def creer_exports(docs: Path) -> tuple[list[Path], Path]:
    """(exports déjà dans la bibliothèque, export à importer pendant la vidéo)."""
    sortie = []
    for nom, f in (("ChatExport_Voyage_Italie", _voyage), ("ChatExport_Famille", _famille),
                   ("ChatExport_Jardin", _jardin), ("ChatExport_Randonnees", _randonnee)):
        root = docs / nom
        root.mkdir(parents=True)
        if f is _randonnee:                      # les deux formats d'export de Telegram Desktop
            (root / "messages.html").write_text(f(root).to_html(), encoding="utf-8")
        else:
            (root / "result.json").write_text(json.dumps(f(root).to_dict(), ensure_ascii=False), encoding="utf-8")
        sortie.append(root)
    return sortie[:3], sortie[3]
