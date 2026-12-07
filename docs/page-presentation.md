# Page de présentation « Découvrir Telegramor »

Page native de l'application qui présente Telegramor : à quoi il sert, ce qu'il
sait faire et comment le prendre en main. Elle fait partie de la fenêtre
principale. Ce n'est **pas** un site Internet : aucune vue HTML, aucun serveur,
aucune ressource distante, aucun accès réseau pour l'afficher.

![Présentation, thème clair](screenshots/presentation_clair.png)

| | |
|---|---|
| ![Présentation, thème sombre](screenshots/presentation_sombre.png) | ![Section Recherche](screenshots/presentation_recherche.png) |
| Thème sombre | Section *Recherche* et son illustration schématique |

## Accès

- Barre latérale : bouton **Découvrir** (au-dessus de *Aide*).
- Menu **Aide › Découvrir Telegramor (présentation)**.
- Écran d'accueil (bibliothèque vide) : bouton **Découvrir Telegramor**.

Pour revenir à l'interface : **Retour à l'application** (barre du haut),
**Échap**, ou l'un des boutons *Commencer à utiliser Telegramor*,
*Retourner à l'application* et *Découvrir Telegramor*. Les actions de
navigation (recherche globale Ctrl+Maj+F, ouverture d'une conversation depuis
la galerie, etc.) referment aussi la présentation.

## Contenu

1. **Accueil** : titre, sous-titre, trois arguments, boutons *Découvrir les
   fonctionnalités* (fait défiler la page) et *Commencer à utiliser
   Telegramor* (ferme la page), illustration d'une bibliothèque de
   conversations.
2. **Pourquoi Telegramor ?** : centralisation, recherche, exploration,
   confidentialité.
3. **Fonctionnalités** : importation, bibliothèque multi-archives, recherche,
   galerie, statistiques, chronologie, puis un encadré *Et aussi* qui cite les
   autres outils existants (Mon espace, exports, protection, IA locale
   facultative…).
4. **Recherche** : bibliothèque entière, conversation, expression exacte,
   exclusion, filtres combinés, navigation entre résultats, mention de SQLite
   FTS5, illustration d'une recherche.
5. **Trois espaces** : conversations, médias, statistiques ; les médias restent
   dans les dossiers d'export d'origine.
6. **Confidentialité** : garanties documentées, illustration d'un ordinateur
   protégé, et rappel des deux fonctions réseau facultatives (vérification des
   mises à jour, serveur Ollama).
7. **Performances** : les quatre mesures du README, avec leur avertissement.
8. **Installation** : paquet Debian (le nom du fichier suit `APP_VERSION`),
   installation depuis les sources, trois étapes, bouton de retour. Chaque
   commande se copie d'un clic.
9. **Conclusion** : bouton *Découvrir Telegramor* (ferme la page) et lien vers
   le dépôt GitHub, qui n'ouvre le navigateur que sur clic.

### Réel ou illustratif

- **Fonctions réelles de la page** : navigation entre sections (puces, menu
  *Sections* en fenêtre étroite), défilement animé, bouton de retour en haut,
  surlignage de la section en cours, copie des commandes, lien GitHub, retour
  à l'application, adaptation au thème et à la largeur.
- **Fonctionnalités décrites** : toutes existent dans Telegramor et sont
  documentées dans le README ; la page n'en appelle aucune.
- **Illustrations** : dessins schématiques (QPainter) avec des données
  fictives, signalés comme tels. Ce ne sont pas des captures d'écran.
- **Chiffres** : uniquement ceux du README, présentés comme des mesures dans
  des conditions de test, pas comme des garanties.

## Architecture

| Fichier | Rôle |
|---|---|
| `ui/landing_page.py` | `LandingPage` (signal `close_requested`), grilles adaptatives, illustrations |
| `app/main_window.py` | pile racine `root_stack` (interface / présentation), `show_presentation()`, `close_presentation()`, entrées de menu et de barre latérale |
| `app/styles.py` | règles QSS `#Landing…`, `#Hero…` de la feuille de style unique |
| `app/icons.py` | nouveaux pictogrammes : compass, layers, cloud-off, lock, monitor, zap, terminal, package, code, arrow-up |
| `tests/test_landing.py` | tests de la page (hors écran) |

- **Pile racine.** Le widget central de la fenêtre est un `QStackedWidget` :
  page 0 = interface existante, inchangée ; page 1 = présentation. Basculer
  de l'une à l'autre ne détruit ni ne recharge rien : la conversation
  ouverte, la position de lecture, la recherche et la bibliothèque restent
  intactes. La barre de menus reste disponible.
- **Création différée.** La page est construite à sa première ouverture :
  aucun coût au démarrage.
- **Thème.** Couleurs tirées des jetons de `app/design.py` ; bandeaux d'en-tête
  et de conclusion en dégradé de bleu profond (variante bleu nuit en sombre).
  `MainWindow.toggle_dark()` appelle `LandingPage.retheme()`, qui reconstruit
  le contenu à la même position de défilement.
- **Largeur.** `ResponsiveGrid` choisit le nombre de colonnes selon la place
  (jamais 3 + 1 pour quatre cartes) ; `ResponsiveRow` empile texte et
  illustration sous un seuil. Les puces de sections cèdent la place à un menu
  quand la barre est étroite. Aucune de ces briques n'impose de largeur
  minimale à la fenêtre.
- **Indépendance.** La page ne lit ni n'écrit la base, n'importe aucun module
  réseau ni QtWebEngine (absent des paquets Debian installés) et ne touche ni
  à l'importation, ni à SQLite, ni au moteur de recherche.

## Tests

`tests/test_landing.py` vérifie :

- la création différée ;
- l'ouverture par le menu, la barre latérale et l'écran d'accueil ;
- la fermeture par chaque bouton et par Échap, avec conversation, sélection et
  bibliothèque conservées ;
- les liens internes, le défilement animé et le retour en haut ;
- les thèmes clair et sombre (avec la page ouverte) ;
- l'absence de débordement horizontal à 980 px et à 700 px, et la largeur
  minimale de la fenêtre inchangée ;
- les textes attendus ;
- l'absence de dépendance réseau, et l'ouverture du lien GitHub seulement sur
  clic.
