# Telegramor — Telegram Archive Explorer

Gestionnaire et explorateur **local** d'archives Telegram exportées par
Telegram Desktop (HTML ou JSON), pour Debian 13 et les distributions dérivées.

- **Explorer** : conversations, recherche plein texte multicritère, galerie,
  chronologie, statistiques et comparaisons.
- **Organiser** : favoris, notes privées, collections, reprise de lecture,
  fils de discussion.
- **Valoriser** : export (HTML, PDF, Markdown, JSON), impression, copie de
  médias.
- **Fiabiliser** : diagnostic, détection des fichiers identiques, sauvegarde
  et restauration, mise à jour d'une archive avec un export plus récent.
- **Protéger** : bibliothèque chiffrée par mot de passe, verrouillage
  automatique, sauvegardes chiffrées, dossier de preuve avec empreintes.

**Tout reste sur votre ordinateur** : aucun compte, aucun service en ligne,
aucune télémétrie.

> **Version 1.6** : galerie filtrable par nom de fichier, favoris, collection
> ou fichiers introuvables ; navigation par semaine ; PDF avec pied de page et
> numéros de page ; tous les tests exécutés en intégration continue grâce à
> une fixture de référence entièrement fictive.
>
> **Version 1.5** : protection par mot de passe (bibliothèque chiffrée,
> verrouillage), texte des images (OCR) et transcription des vocaux en local,
> liens / contacts / documents, frise chronologique, dossier de preuve, mise à
> jour d'une archive, import JSON, mesure des performances de l'IA, fichiers
> AppImage et Flatpak.
>
> **Version 1.4** : IA locale facultative avec Ollama (recherche par le sens,
> assistant qui cite ses sources), sans aucun service en ligne.
>
> **Version 1.3** : données personnelles (favoris, notes, collections, lecture),
> fils de discussion, exports et impression, statistiques comparatives,
> diagnostic, fichiers identiques, sauvegarde et restauration, vérification des
> composants, intégration continue. Détails :
> [docs/rapport-evolutions-fonctionnelles.md](docs/rapport-evolutions-fonctionnelles.md).

![Lecture d'une conversation avec une note personnelle et des favoris](docs/screenshots/lecture_notes_favoris.png)

*Toutes les captures utilisent un jeu de données entièrement fictif.*

| | |
|---|---|
| ![Mon espace : collections](docs/screenshots/mon_espace_collections.png) | ![Recherche multicritère](docs/screenshots/recherche_filtres.png) |
| **Mon espace** : favoris, notes, collections | **Recherche** : filtres, historique, recherches enregistrées |
| ![Fil de discussion](docs/screenshots/fil_discussion.png) | ![Comparaison statistique](docs/screenshots/statistiques_comparaison.png) |
| **Fil de discussion** reconstitué à partir des citations | **Comparer** deux conversations, années ou périodes |
| ![Diagnostic](docs/screenshots/diagnostic.png) | ![Reprise de lecture](docs/screenshots/reprise_lecture.png) |
| **Diagnostic** de la bibliothèque | **Reprise de lecture** là où vous vous étiez arrêté |
| ![Galerie filtrée sur une collection](docs/screenshots/galerie_filtres.png) | |
| **Galerie** filtrée par nom, favoris, collection ou fichiers introuvables | |

**Découvrir Telegramor** : une page de présentation intégrée à l'application
(barre latérale *Découvrir* ou *Aide › Découvrir Telegramor*) explique les
fonctionnalités, la confidentialité et la prise en main, sans aucune connexion.
Détails : [docs/page-presentation.md](docs/page-presentation.md).

Interface en thème clair ou sombre (Ctrl+Maj+D). Système de design :
[docs/rapport-refonte-graphique.md](docs/rapport-refonte-graphique.md).

## Installation par paquet .deb (Debian 13)

Téléchargez le fichier `.deb` de la [dernière version](https://github.com/nouhailler/telegramor/releases/latest), puis :

```bash
sudo apt install ./telegram-archive-explorer_1.6.0_all.deb
```

L'application apparaît dans le menu (« Telegram Archive Explorer ») et se lance
aussi avec la commande `telegram-archive-explorer`. Les dépendances (PySide6,
BeautifulSoup, lxml) sont installées par `apt` ; la lecture vidéo intégrée est
recommandée et installée par défaut, comme l'impression directe. Pour
reconstruire le paquet depuis les sources : `./packaging/build_deb.sh`
(résultat dans `dist/`).

- **Mise à jour** : installez simplement le nouveau `.deb` par-dessus
  l'ancien. Votre bibliothèque et vos données personnelles sont conservées
  et migrées automatiquement, sans perte.
- **Désinstallation** : `sudo apt remove telegram-archive-explorer`. Vos
  données (bibliothèque, notes, paramètres) ne sont **jamais** supprimées par
  le paquet ; effacez vous-même les dossiers listés plus bas si vous le
  souhaitez.

### Composants facultatifs

| Composant | Paquet Debian 13 | Sans lui |
|---|---|---|
| Lecteur vidéo intégré | `python3-pyside6.qtmultimedia python3-pyside6.qtmultimediawidgets` | les vidéos s'ouvrent avec le lecteur du système |
| Impression directe | `python3-pyside6.qtprintsupport` | une page prête à imprimer s'ouvre dans le navigateur |
| Images SVG des exports | `qt6-svg-plugins` | certains autocollants ne s'affichent pas |
| Police Inter | `fonts-inter` | police de l'environnement (Cantarell, Noto…) |
| Protection par mot de passe | `python3-cryptography` (recommandé, installé par défaut) | la protection n'est pas proposée |
| Recherche par le sens plus rapide | `python3-numpy` | calcul plus lent sur de grosses bibliothèques |
| Texte des images (OCR) | `tesseract-ocr tesseract-ocr-fra` | le texte des images n'est pas cherchable |
| Transcription des vocaux | `ffmpeg` + whisper.cpp, ou faster-whisper (pip) | les vocaux ne sont pas cherchables |

**Aide › Composants installés** indique ce qui manque et fournit la commande
d'installation à copier. L'application n'installe jamais rien elle-même. Si
un composant obligatoire manque, `telegram-archive-explorer` l'explique dans
le terminal au lieu de planter.

## Windows 10 et 11 (expérimental)

Une version Windows 64 bits autonome est construite par l'intégration
continue (`packaging/windows/`, PyInstaller). Elle se présente sous la forme
d'un dossier à décompresser : `Telegramor-<version>-windows-x64.zip`
(≈ 70 Mo), sans installation ni droits d'administrateur. Lancez
`Telegramor.exe`.

- **Premier lancement** : l'application n'est pas signée par un certificat
  payant. Windows SmartScreen affiche donc « Windows a protégé votre
  ordinateur » : *Informations complémentaires* › *Exécuter quand même*.
  Vérifiez l'archive avec son empreinte SHA-256 publiée.
- **Données** : bibliothèque dans
  `%LOCALAPPDATA%\telegram-archive-explorer\`, réglages dans
  `%APPDATA%\TelegramArchiveExplorer\TelegramArchiveExplorer.ini`. Pour
  mettre à jour, remplacez le dossier de l'application : vos données restent
  en place.
- **Protection par mot de passe** : Windows n'offre pas de dossier en mémoire
  vive. Pendant l'utilisation, la copie déchiffrée est donc conservée **sur le
  disque**, dans un dossier privé de votre compte, puis effacée à la
  fermeture. L'application l'indique dans *Fichier › Protection par mot de
  passe*.
- **Composants facultatifs** : *Aide › Composants installés* donne les
  commandes `winget` (Tesseract, FFmpeg). Pour l'IA locale, installez Ollama
  pour Windows.
- **Construire soi-même** (PowerShell, Python 3.11 ou plus) :

```powershell
py -m pip install -r packaging\windows\requirements-windows.txt
powershell -ExecutionPolicy Bypass -File packaging\windows\build_windows.ps1
```

La CI exécute toute la suite de tests sous Windows, construit l'application,
puis l'essaie : import d'un export fictif en ligne de commande, avec plusieurs
processus, et démarrage de l'interface hors écran. L'affichage réel sur un
bureau Windows reste à valider.

## Autres distributions : AppImage et Flatpak (expérimental)

Les fichiers de construction sont fournis, mais n'ont pas encore été
construits ni testés :
- **AppImage** : `./packaging/appimage/build_appimage.sh` produit
  `dist/Telegramor-<version>-x86_64.AppImage`, avec son propre Python et
  PySide6. Il faut un accès réseau pour les téléchargements (Python portable,
  appimagetool, paquets PyPI).
- **Flatpak** : `packaging/flatpak/io.github.nouhailler.Telegramor.yml`,
  basé sur `io.qt.PySide.BaseApp`. Les commandes de construction sont en
  tête du fichier. Dans le bac à sable, la bibliothèque se trouve dans
  `~/.var/app/io.github.nouhailler.Telegramor/`.

## Installation depuis les sources (Debian 13)

```bash
sudo apt install python3 python3-venv python3-pip python3-bs4 python3-lxml \
                 python3-pyside6.qtwidgets python3-pyside6.qtsvg
# facultatif, police recommandée pour l'interface :
sudo apt install fonts-inter
# facultatif, pour lire les vidéos dans l'application :
sudo apt install python3-pyside6.qtmultimedia python3-pyside6.qtmultimediawidgets
./install.sh              # ou ./install.sh --raccourci pour l'ajouter au menu
```

`install.sh` crée un environnement virtuel `.venv` (avec accès aux paquets
système, pour réutiliser le PySide6 de Debian), installe `requirements.txt`
puis exécute les tests.

## Utilisation

```bash
./run.sh                  # interface graphique
```

Menu **Fichier → Importer un dossier d'export…** (Ctrl+O), puis choisir le
dossier `ChatExport_…` produit par Telegram Desktop. Un rapport d'importation
s'affiche à la fin. Réimporter le même dossier remplace ses messages, sans
doublon.

| Action | Raccourci |
|---|---|
| Importer un dossier / des fichiers HTML | Ctrl+O / Ctrl+Shift+O |
| Bibliothèque des archives | Ctrl+L |
| Galerie multimédia | Ctrl+M |
| Galerie : copier la sélection vers un dossier | Ctrl+Maj+C |
| Statistiques | Ctrl+Maj+S |
| Jour précédent / suivant | Ctrl+PgPréc / Ctrl+PgSuiv (Maj : mois ; Alt : semaine) |
| Chronologie (années, mois, jours) | Ctrl+T |
| Liste de tous les raccourcis | F1 |
| Présentation de Telegramor (fermer : Échap) | Aide › Découvrir Telegramor |
| Rechercher une conversation par son nom | Ctrl+K |
| **Rechercher dans toutes les conversations** | Ctrl+Maj+F |
| Rechercher dans la conversation ouverte | Ctrl+F (Entrée / Maj+Entrée : précédent / suivant) |
| Recherche avancée (filtres) | Ctrl+Maj+A |
| Fermer la recherche | Échap |
| Aller à une date | Ctrl+G (ou clic sur la date affichée en haut) |
| Premier / dernier message | Ctrl+Début / Ctrl+Fin |
| Revenir après un saut (réponse, date) | Alt+← |
| Panneau d'informations | Ctrl+I |
| Zoom avant / arrière / normal | Ctrl++ / Ctrl+− / Ctrl+0 |
| Mode sombre | Ctrl+Shift+D |
| **Mon espace** : favoris, notes, collections | Ctrl+B |
| **Reprendre la lecture** (premier message non consulté) | Ctrl+R |
| **Exporter / imprimer** la conversation | Ctrl+E / Ctrl+P |
| **Assistant local** (Ollama, facultatif) | Ctrl+J |

- **Galerie multimédia** (Ctrl+M) : photos, vidéos, GIF et autocollants,
  fichiers, audio, liens de toute la bibliothèque ; filtres conversation,
  expéditeur, année, tri ; taille des miniatures réglable ; double-clic pour
  ouvrir, clic droit pour *aller au message* ou ouvrir le dossier.
  Second rang de filtres (1.6) :
  - **nom de fichier** (ou partie de l'adresse, dans l'onglet *Liens*) ;
  - **Afficher** : tous les éléments, *Mes favoris*, *Fichiers introuvables*
    (d'après le dernier contrôle : importation ou *Vérifier l'archive*) ou
    une **collection**. Ces filtres se combinent avec les autres, avec
    *Masquer les fichiers identiques* et avec *Tout copier…*.
- **Copier des médias vers un dossier** : dans la galerie, sélectionnez
  plusieurs éléments (Ctrl + clic, Maj + clic pour une plage, Ctrl+A), puis
  *Copier la sélection…* (Ctrl+Maj+C) ; *Tout copier…* prend tous les éléments
  de l'onglet avec les filtres en cours (par exemple toutes les photos de Zoé
  en 2024). Dans une conversation, le clic droit sur les onglets *Médias* et
  *Fichiers* du panneau de droite propose la même copie. Options : noms
  d'origine ou précédés de la date du message, un sous-dossier par
  conversation, date des fichiers copiés = date du message. Les fichiers de
  l'export sont seulement lus ; aucun fichier existant n'est écrasé (suffixe
  « (2) » en cas de nom déjà pris) ; les fichiers absents de l'export sont
  ignorés et signalés.
- **Statistiques** (Ctrl+Maj+S) : pour la bibliothèque, une conversation ou
  un expéditeur : messages, jours actifs, jour le plus actif, records de jours
  d'affilée et de silence, messages par mois (un clic ouvre le mois),
  par heure, par jour de la semaine, carte jour × heure, expéditeurs, médias,
  mots les plus fréquents.
- **Chronologie** : onglet *Dates* du panneau d'informations, avec années, mois
  et jours dotés d'une barre d'activité ; un clic y mène. Le jour affiché y est
  suivi pendant la lecture.
- **Plusieurs archives** : importez autant d'exports que vous voulez, dans
  n'importe quel ordre. Les messages présents dans plusieurs exports (même
  identifiant Telegram dans la même conversation) ne sont affichés et
  recherchés qu'une fois ; les exports qui se recoupent forment une seule
  conversation, dans l'ordre chronologique. Une conversation renommée entre
  deux exports est reconnue et fusionnée.
- **Bibliothèque des archives** (Ctrl+L) : état de chaque archive (OK /
  introuvable), conversations, messages, messages en commun, médias, période,
  date d'import ; actions *Réindexer*, *Vérifier l'intégrité*, *Localiser…*
  (archive déplacée ou disque externe renommé), *Renommer…*, *Rapport
  d'import*, *Retirer…* (les fichiers ne sont jamais supprimés),
  *Reconstruire l'index de recherche*.
- **Filtre par archive** au-dessus de la liste des conversations (visible dès
  qu'il y a plusieurs archives).
- **Recherche globale** : la barre en haut de la fenêtre interroge toutes
  les conversations de toutes les archives. Les résultats (conversation,
  expéditeur, date, extrait surligné, type, archive) remplacent la liste de
  gauche ; un clic ouvre la conversation sur le message, surligné, et les
  résultats restent affichés pour passer au suivant. Casse et accents sont
  ignorés (« cafe » trouve « Café »).
  Syntaxe : `"expression exacte"`, `-mot` pour exclure ; par défaut un mot
  trouve aussi ses suites (« vac » → « vacances »).
- **Filtres** (bouton « Filtres ▾ ») : conversation, archive, expéditeur,
  période, type (photos, vidéos, audio, fichiers, liens…), pièce jointe, lien,
  nom de fichier, tri (pertinence, plus récents, plus anciens). Ils
  fonctionnent aussi sans texte (« toutes les vidéos de Paul en 2024 »).
- Cliquer sur une **citation** amène au message d'origine (surligné) ;
  « ← » ou Alt+← ramène au point de départ.
- **Mois ▾** : navigation par année et par mois.
- **Clic droit** sur une bulle : copier le texte, un lien, la date, ouvrir
  le fichier ou son dossier.
- Les **photos** s'ouvrent en grand (←/→ pour naviguer, Ctrl+molette pour
  zoomer) ; les **vidéos** dans le lecteur intégré ou celui du système.
- Les fichiers manquants sont signalés dans la bulle, sans bloquer la lecture.
- **Affichage → Mon nom…** : choisir quels messages s'affichent à droite
  (détection automatique d'après vos réactions).
- Au redémarrage, l'application rouvre la dernière conversation à l'endroit
  où vous l'aviez laissée.

### Organisation personnelle (nouveau en 1.3)

Ces données sont créées dans Telegramor. Elles sont stockées localement,
séparées des données Telegram, et ne sont **jamais** écrites dans les exports
Telegram ni incluses dans les exports de conversations.

- **Favoris** : clic droit sur un message › *Ajouter aux favoris* (étoile dans
  la bulle). À ne pas confondre avec les messages épinglés dans Telegram, qui
  restent affichés comme des événements de la conversation.
- **Notes privées** : clic droit › *Ajouter une note…* ; la note apparaît
  sous le message, dans un encadré distinct (« Ma note »). Elles sont
  recherchables sans savoir dans quelle conversation elles se trouvent (casse
  et accents ignorés).
- **Collections** : clic droit › *Ajouter à une collection* (messages, et
  médias depuis la galerie). Un élément peut appartenir à plusieurs
  collections ; aucun fichier n'est déplacé ; supprimer une collection ne
  supprime rien d'autre.
- **Mon espace** (Ctrl+B, barre latérale) regroupe ces éléments, avec :
  - pour les favoris : filtres par conversation, expéditeur et période, et tri
    par date ;
  - pour les notes : la recherche ;
  - pour les collections : les filtres par type et la recherche ;
  - partout : *Aller au message* et *Exporter…* ;
  - en bas : *Exporter mes données personnelles…* (JSON, action distincte et
    explicite).
- **Reprise de lecture** : Telegramor retient le message le plus avancé que
  vous avez consulté dans chaque conversation. À la visite suivante, un repère
  « Reprise de lecture » le signale ; *Aller › Reprendre la lecture* (Ctrl+R)
  mène au premier message non consulté. Clic droit › *Marquer comme lu
  jusqu'ici* pour le déplacer, ou *Aller › Réinitialiser*. C'est un suivi
  local, sans rapport avec les accusés de lecture de Telegram.
- **Fils de discussion** : clic droit › *Afficher le fil* reconstitue
  l'échange (message d'origine et réponses, récursivement) à partir des
  citations de l'export. Un message cité absent des archives est signalé,
  jamais deviné.

### Exports, impression, statistiques

- **Exporter** une conversation entière ou une période (Ctrl+E), les
  résultats d'une recherche, des favoris ou une collection :
  - formats : HTML autonome et imprimable, PDF (A4, pied de page avec titre
    et « page n / total »), Markdown ou JSON ;
  - option *copier les pièces jointes à côté du document* ;
  - un aperçu (nombre de messages, période, participants, pièces jointes)
    précède la validation ;
  - le contenu est entièrement échappé, sans aucun script.
- **Imprimer** (Ctrl+P) : boîte d'impression du système si
  `python3-pyside6.qtprintsupport` est installé, sinon page prête à imprimer
  dans le navigateur. Mise en page A4, en-tête de conversation, séparateurs
  de jours, messages non coupés entre deux pages.
- **Statistiques** :
  - filtres : période, mots à exclure ;
  - expressions fréquentes (groupes de deux et trois mots) ;
  - un clic sur un mot lance la recherche ;
  - exports : données en CSV, tableau de bord en image PNG ;
  - *Comparer…* : deux conversations, deux années ou deux périodes, avec des
    indicateurs ramenés à la durée de chaque période et un export CSV.
- **Recherche** : filtre *Réponse à un message*. Le bouton signet du panneau
  de résultats donne accès à l'historique, aux recherches enregistrées et à
  l'export des résultats.

### IA locale avec Ollama (facultative, nouveau en 1.4)

Telegramor peut utiliser un modèle d'IA qui tourne **sur votre ordinateur**
grâce à [Ollama](https://ollama.com). Aucun service en ligne n'est utilisé, et
la fonction est désactivée par défaut. Telegramor ne télécharge aucun modèle :
vous installez vous-même Ollama et les modèles de votre choix.

```bash
ollama pull nomic-embed-text   # recherche par le sens (≈ 270 Mo)
ollama pull qwen2.5:7b         # assistant (≈ 4,7 Go ; prévoir ≈ 8 Go de mémoire libre)
sudo apt install python3-numpy # facultatif : accélère la recherche par le sens
```

1. **Recherche › IA locale : réglages et index** :
   - vérifiez l'adresse du serveur (par défaut `http://localhost:11434`) ;
   - cliquez sur *Tester la connexion*, puis choisissez le modèle de
     l'assistant et le modèle d'embeddings ;
   - cochez *Activer*, puis lancez *Indexer les messages*. L'indexation est
     incrémentale, interruptible, et reprend là où elle s'est arrêtée.
2. **Recherche par le sens** : dans les filtres, le mode *Par le sens (IA
   locale)* retrouve des messages par leur signification. Par exemple,
   « déménagement » trouve « appartement », « changement d'adresse ».
   Les filtres habituels s'appliquent.
3. **Assistant local** (Ctrl+J) : il répond à une question ou résume une
   conversation ou une période.
   - Telegramor choisit d'abord, sur votre ordinateur, les messages
     pertinents. Il ne transmet au modèle que ces extraits, jamais vos notes
     personnelles.
   - Chaque réponse **cite ses sources** : un clic ouvre le message. La liste
     des messages transmis est affichée.
   - Une citation qui ne correspond à aucun extrait est signalée. Les
     déductions sont préfixées « Interprétation : ».
   - Si les messages trouvés ne suffisent pas, l'assistant le dit.

Sans Ollama, ou s'il est arrêté, tout le reste de Telegramor fonctionne
normalement. Un serveur Ollama situé sur une autre machine est possible :
une mise en garde rappelle alors que les messages lui seront transmis.

### Mesurer les performances de l'IA (nouveau en 1.5)

Dans **Recherche › IA locale : réglages et index**, le bouton *Mesurer les
performances* indique, sur l'ordinateur où tourne Ollama :
- la vitesse d'indexation (messages par seconde) et la durée estimée de
  l'indexation complète ;
- le temps d'une réponse de l'assistant et la vitesse de génération
  (jetons par seconde) ;
- des recommandations : modèle plus léger, taille des lots, volume d'extraits.

Les *réglages avancés* (taille des lots d'indexation, volume d'extraits envoyé
à l'assistant, fenêtre de contexte) s'ajustent ensuite selon ces mesures. La
mesure n'écrit rien dans la bibliothèque. Le rapport peut être copié.

### Frise chronologique (nouveau en 1.5)

Dans l'assistant (Ctrl+J), *Frise chronologique* liste les événements datés
(rendez-vous, voyages, décisions, échéances) de la conversation choisie, ou
d'un sujet saisi dans le champ de question. Chaque événement renvoie à ses
messages sources ; un événement sans source valide est signalé « non
sourcé ». Les dates proviennent du modèle : vérifiez-les dans les messages
cités.

### Protection par mot de passe (nouveau en 1.5)

**Fichier › Protection par mot de passe** chiffre toute la bibliothèque :
messages indexés, notes, favoris, collections, historique de recherche,
textes des médias, index de l'IA.
- Sur le disque, il ne reste que le fichier chiffré
  `bibliotheque.sqlite.chiffre` (AES-256-GCM, clé dérivée du mot de passe
  par scrypt). Le fichier en clair est supprimé après vérification.
- Le mot de passe est demandé à chaque ouverture. Pendant l'utilisation, une
  copie de travail déchiffrée est conservée **en mémoire vive** (dossier
  privé `$XDG_RUNTIME_DIR`), rechiffrée toutes les 5 minutes si elle a
  changé, au verrouillage et à la fermeture, puis effacée.
- Telegramor se **verrouille** après 15 minutes d'inactivité (délai réglable,
  ou jamais) ; *Fichier › Verrouiller* (Ctrl+Maj+L) le fait immédiatement.
- Les **sauvegardes** créées ensuite sont chiffrées avec le même mot de passe
  (fichier `.tae`) ; la restauration demande ce mot de passe.
- Le mot de passe peut être changé, et la protection retirée.
- Limites : un mot de passe oublié ne peut pas être récupéré. Les exports
  Telegram d'origine ne sont pas chiffrés par Telegramor (protégez-les avec
  un dossier ou un disque chiffré). Les anciennes sauvegardes non chiffrées
  restent lisibles. Sur un disque SSD, la suppression du fichier en clair
  n'efface pas physiquement ses anciens blocs : activez la protection dès le
  début, ou utilisez un disque chiffré.

En ligne de commande, `importer … --enregistrer` demande le mot de passe si
la bibliothèque est protégée.

### Texte des images et transcription des vocaux (nouveau en 1.5)

**Recherche › Texte des images et transcriptions** calcule, sur votre
ordinateur :
- le **texte contenu dans les images** (captures d'écran, photos de
  documents, tickets) avec Tesseract ;
- la **transcription des messages vocaux** (et, sur option, des vidéos) avec
  faster-whisper ou whisper.cpp.

```bash
sudo apt install tesseract-ocr tesseract-ocr-fra   # OCR
sudo apt install ffmpeg                             # pour whisper.cpp
# Transcription, au choix :
#  - faster-whisper, dans un environnement virtuel : python3 -m pip install faster-whisper
#  - whisper.cpp compilé (exécutable « whisper-cli ») et un modèle ggml-small.bin
```

Le texte obtenu devient cherchable (recherche globale, assistant) et
s'affiche sous le média, marqué « Texte lu dans l'image » ou « Transcription
automatique ». Le traitement est interruptible et reprend là où il s'est
arrêté ; les médias en erreur peuvent être réessayés. Les fichiers d'origine
ne sont jamais modifiés. faster-whisper n'utilise que les modèles déjà
présents, sauf si vous autorisez explicitement leur téléchargement unique.
La transcription est lente sans machine puissante.

### Liens, contacts et documents (nouveau en 1.5)

**Recherche › Liens, contacts et documents** (Ctrl+Maj+K) rassemble, par
conversation et par période :
- les **liens** partagés, regroupés (www, barre finale…) avec leur domaine ;
- les **adresses e-mail** et les **numéros de téléphone** (06 12 34 56 78 et
  +33 6 12 34 56 78 sont reconnus comme le même numéro) ;
- les **documents** joints.

Chaque valeur indique son nombre de messages et ses dates. On déplie la ligne
pour voir les messages, et un double-clic ouvre le message. L'export CSV est
disponible. Le relevé se fait localement par expressions régulières. Aucun
lien n'est ouvert sans votre demande.

### Dossier de preuve (nouveau en 1.5)

**Fichier › Dossier de preuve** exporte une conversation (sur une période),
vos favoris ou une collection dans une archive ZIP qui contient :
- les messages (`messages.html`) et un rapport PDF ;
- les pièces jointes copiées à l'identique, avec leur date de modification
  d'origine ;
- un `manifeste.json` de provenance : archive, fichier HTML, identifiant
  Telegram, date brute exportée et empreinte SHA-256 de chaque message et de
  chaque pièce. Il contrôle aussi les fichiers d'origine depuis leur
  importation : inchangés, modifiés ou absents ;
- `empreintes.sha256`, vérifiable avec `sha256sum -c empreintes.sha256`.

L'empreinte SHA-256 du ZIP est affichée à la fin, pour être conservée ou
horodatée par un tiers. Ce dossier permet de détecter toute modification
ultérieure. Ce n'est ni un horodatage certifié ni une signature
électronique. Les notes personnelles n'y figurent jamais.

### Mettre à jour une archive (nouveau en 1.5)

Dans la **bibliothèque des archives**, *Mettre à jour…* ajoute un export plus
récent des mêmes conversations :
- seuls les **nouveaux messages** apparaissent ;
- favoris, notes et collections sont conservés, ainsi que les textes des
  images, les transcriptions et l'index de l'IA : ils sont reportés sur les
  messages identiques ;
- si l'ancien export ne contient aucun message absent du nouveau, Telegramor
  propose de le retirer de la bibliothèque (ses fichiers ne sont pas
  supprimés) ; sinon les deux sont conservés, pour ne rien perdre.

La réimportation d'un même dossier (*Réindexer*) conserve aussi ces données
calculées.

### Exports JSON de Telegram (nouveau en 1.5)

Les exports « lisibles par machine » (`result.json`) de Telegram Desktop
s'importent comme les exports HTML : un dossier contenant `result.json`, ou
le fichier lui-même (*Importer des fichiers HTML ou JSON*). L'export complet
du compte est pris en charge. Les dates exactes, les expéditeurs, les
réponses, les réactions, la mise en forme et les médias sont lus. Un même
échange exporté en HTML puis en JSON est reconnu et fusionné, sans doublon.

### Maintenance

- **Fichier › Diagnostic de la bibliothèque** contrôle :
  - l'intégrité SQLite, les références entre tables et l'index de recherche ;
  - les archives introuvables et les fichiers HTML modifiés ;
  - les médias manquants et les chemins invalides ;
  - les fichiers non référencés, les réponses orphelines et les dates
    manquantes ;
  - les données personnelles dont le message a disparu.

  Le rapport est exportable. Aucune correction n'est automatique : la
  reconstruction de l'index reste une action explicite.
- **Fichier › Fichiers identiques** calcule les empreintes SHA-256 des
  médias (en arrière-plan, interruptible) et liste les fichiers strictement
  identiques avec leur provenance. Dans la galerie, *Masquer les fichiers
  identiques* n'en montre qu'une occurrence, et le clic droit propose les
  autres occurrences. Rien n'est jamais supprimé.
- **Fichier › Sauvegarde et restauration** : voir plus bas.
- **Aide › Rechercher une mise à jour** (voir *Confidentialité*).

### Ligne de commande

```bash
./run.sh importer CHEMIN                     # rapport seul
./run.sh importer CHEMIN --enregistrer       # rapport + ajout à la bibliothèque
./run.sh importer CHEMIN --json rapport.json --messages messages.json
./run.sh --db autre.sqlite                   # utiliser une autre bibliothèque
```

## Données et sauvegarde

| Élément | Emplacement |
|---|---|
| Bibliothèque : messages importés, index, données personnelles | `~/.local/share/telegram-archive-explorer/bibliotheque.sqlite` |
| Bibliothèque protégée par mot de passe | `…/bibliotheque.sqlite.chiffre` (copie de travail pendant l'utilisation : `$XDG_RUNTIME_DIR/telegram-archive-explorer/`, en mémoire vive) |
| Paramètres | `~/.config/TelegramArchiveExplorer/TelegramArchiveExplorer.conf` |
| Cache d'icônes et pages d'impression | `~/.cache/…` |
| Exports Telegram (HTML, médias) | là où vous les avez placés : **jamais modifiés ni copiés** |

Dans la base SQLite, les données importées (tables `archives`, `messages`,
`medias`…) et vos données personnelles (tables `user_*`) sont séparées. Ces
dernières désignent un message par le couple (conversation, identifiant
Telegram) : elles survivent à la réindexation, à la suppression puis à la
réimportation d'une archive. Les migrations de schéma sont versionnées et
non destructives.

**Sauvegarde** (*Fichier › Sauvegarde et restauration*) : une archive ZIP
privée (droits 0600) contenant :

- vos données personnelles ;
- la bibliothèque complète, copiée de façon cohérente par l'API de
  sauvegarde SQLite, même pendant l'utilisation ;
- les paramètres.

Les exports Telegram ne sont pas inclus : conservez-les de votre côté.

**Restauration** : la sauvegarde est vérifiée (empreintes, intégrité SQLite)
avant tout remplacement. Trois choix sont proposés :

- fusionner les données personnelles ;
- les remplacer ;
- restaurer toute la bibliothèque. L'ancienne base est alors conservée à côté
  et l'application redémarre.

Sur un autre ordinateur, relocalisez ensuite les archives (*Bibliothèque des
archives › Localiser…*).

## Dépannage

| Symptôme | Solution |
|---|---|
| « composants obligatoires manquants » au lancement | exécuter la commande `sudo apt install …` affichée |
| Les vidéos s'ouvrent dans un autre lecteur | installer le lecteur intégré (voir *Composants facultatifs*) |
| « Archive introuvable » | brancher le disque ou *Bibliothèque des archives › Localiser…* |
| Médias manquants | l'export a été fait sans les médias : réexporter depuis Telegram Desktop avec les médias |
| Recherche incohérente | *Fichier › Diagnostic*, puis *Reconstruire l'index de recherche* |
| Retrouver un état antérieur | *Fichier › Sauvegarde et restauration › Restaurer* |

## Tests

```bash
.venv/bin/python -m pytest
```

Les tests couvrent :

- le parseur (fichier de référence fictif et cas synthétiques) et les médias ;
- l'importation, séquentielle et parallèle, avec des résultats identiques ;
- la base SQLite et ses migrations, dont v2 → v3 sans perte ;
- la bibliothèque multi-archives ;
- le moteur de recherche, dont la performance sur 200 000 messages ;
- les données personnelles ;
- le diagnostic, les fichiers identiques, la sauvegarde et la restauration
  (dont les fichiers altérés) ;
- les exports (échappement HTML, confidentialité), les statistiques et les
  comparaisons ;
- les dépendances et la vérification des mises à jour, simulée sans réseau ;
- l'interface, rendue hors écran, dont la page de présentation.

Les nouvelles fonctions sont testées sur des données entièrement
synthétiques.

**Intégration continue** (`.github/workflows/ci.yml`) : à chaque push et
pull request, un conteneur Debian 13 :

1. installe les paquets PySide6 de Debian ;
2. exécute flake8 (règles pyflakes) et toute la suite pytest ;
3. construit le `.deb`, vérifie son contenu et ses métadonnées ;
4. l'installe et contrôle les dépendances.

Le paquet et les résultats des tests sont conservés comme artefacts.
L'interface y est testée hors écran : son rendu visuel n'est pas vérifié en
CI.

Le fichier de référence `tests/fixtures/synthetic/reference_messages.html`
reproduit la structure d'un vrai export Telegram Desktop (messages joints,
réactions, réponse, photos, vidéo dont la miniature porte un autre nom), avec
un contenu **entièrement fictif**. Il est publié : depuis la 1.6, la totalité
des tests s'exécute aussi en CI, sans aucun test ignoré. Aucune archive
personnelle n'est utilisée dans les tests ni dans les artefacts.

## Performances mesurées

| Opération (100 000 messages, 100 fichiers) | Temps |
|---|---|
| Analyse HTML (8 processus en parallèle) | ≈ 21 s (71 s en séquentiel) |
| Enregistrement en bibliothèque + index plein texte | ≈ 11 s |
| Ouverture d'une conversation | < 10 ms |
| Recherche (200 000 messages, toutes combinaisons testées) | < 0,3 s |

## Architecture

```
main.py                     point d'entrée (interface ou ligne de commande)
app/        main_window.py  fenêtre principale, menus, importation
            settings.py     paramètres persistants (QSettings)
            design.py       système de design : couleurs, typographie, espacements
            icons.py        pictogrammes SVG colorés selon le thème
            styles.py       feuille de style unique (thèmes clair / sombre)
importer/                   parseurs HTML et JSON, détection, médias, rapport
database/   db_manager.py   connexion SQLite, migrations (PRAGMA user_version)
            repositories.py écriture des imports, lectures paginées
            search_engine.py recherche FTS5 + filtres, surlignage
            semantic.py     point d'extension pour une recherche sémantique
            models.py       objets de lecture pour l'interface
services/   indexing_service.py  importation dans un thread
            media_service.py     miniatures asynchrones + cache, ouverture système
            navigation_service.py historique des sauts
            statistics_service.py statistiques, comparaisons, export CSV
            personal_data.py     favoris, notes, collections, lecture, recherches
            threads.py           fils de discussion (citations)
            conversation_export.py export HTML / PDF / Markdown / JSON, impression
            media_dedup.py       empreintes SHA-256, fichiers identiques
            diagnostics.py       diagnostic de la bibliothèque
            backup.py            sauvegarde et restauration
            dependencies.py      composants obligatoires et facultatifs
            update_check.py      vérification facultative des versions
            ollama_client.py     client de l'API Ollama (IA locale)
            semantic_search.py   recherche par le sens (embeddings locaux)
            assistant.py         questions, résumés et frise, avec sources citées
            ai_benchmark.py      mesure des performances de l'IA locale
            vault.py             protection par mot de passe (chiffrement AES-256-GCM)
            media_text.py        OCR (Tesseract) et transcription (whisper) locaux
            entities.py          liens, adresses e-mail, numéros, documents
            evidence.py          dossier de preuve (empreintes, manifeste)
ui/         conversation_list.py, message_view.py, message_widgets.py,
            information_panel.py, media_gallery.py, media_viewer.py, formatting.py,
            global_search.py, advanced_search.py, find_bar.py, archive_library.py,
            gallery_window.py, statistics_window.py, timeline.py, export_dialog.py,
            components.py, personal_window.py (Mon espace, notes, fils),
            conversation_export_dialog.py, tools_dialogs.py (diagnostic,
            fichiers identiques, sauvegarde, composants, mises à jour),
            assistant_window.py (IA locale : réglages, index, assistant, frise),
            security_dialogs.py, media_text_dialog.py, entities_window.py,
            evidence_dialog.py, landing_page.py (page de présentation)
tests/
docs/       ETAPE1…5, rapport-refonte-graphique.md, audit-fonctionnel-initial.md,
            rapport-evolutions-fonctionnelles.md, page-presentation.md, screenshots/
```

## Sécurité et confidentialité

- Les fichiers d'export ne sont jamais modifiés (vérifié par un test).
- Le JavaScript des exports n'est jamais exécuté ; le HTML est assaini par
  liste blanche avant stockage et affichage.
- Les chemins de médias sont lus tels quels, jamais reconstruits ; un chemin
  sortant de l'archive est signalé et non consulté.
- Seuls les liens `http(s)` et `mailto` sont ouverts dans le navigateur, et
  uniquement sur clic de l'utilisateur.
- Les requêtes SQL sont paramétrées. Les exports HTML et le texte affiché
  sont échappés. La restauration ne lit que les fichiers attendus de
  l'archive ZIP et vérifie leurs empreintes.
- Les sauvegardes et l'export des données personnelles sont créés avec des
  droits privés (0600). Aucun journal ne contient le contenu des messages.
- **IA** : uniquement locale (Ollama), désactivée par défaut, sans aucune
  API d'IA en ligne. OCR et transcription sont eux aussi locaux.
- **Chiffrement** (facultatif) : bibliothèque et sauvegardes chiffrées en
  AES-256-GCM, clé dérivée par scrypt ; copie de travail en mémoire vive,
  effacée à la fermeture (voir *Protection par mot de passe*).
- **Réseau** : aucune connexion vers Internet, à une seule exception
  facultative.
  *Aide › Rechercher une mise à jour*, ou la vérification hebdomadaire
  (désactivée par défaut, activable dans le menu Aide), envoie une requête
  HTTPS GET à `api.github.com/repos/nouhailler/telegramor/releases/latest` :
  - aucun cookie, identifiant, contenu ou historique n'est transmis ;
  - l'en-tête User-Agent est générique ;
  - comme toute requête web, elle révèle l'adresse IP à GitHub ;
  - rien n'est téléchargé ni installé : seul un lien vers la page officielle
    est proposé.

## État du projet et limitations connues

- Formats d'export pris en charge : HTML et JSON de Telegram Desktop.
- Version Windows : tests, construction et démarrage vérifiés en CI
  (`windows-latest`), mais pas encore essayée sur un vrai bureau Windows. La
  protection par mot de passe y garde la copie de travail sur le disque.
- L'IA locale, l'OCR et la transcription n'ont été testés qu'avec des moteurs
  simulés (faux serveur Ollama, faux exécutables tesseract, whisper-cli et
  ffmpeg) : leur qualité et leur vitesse réelles dépendent des modèles et de
  l'ordinateur. Ils sont à valider sur une machine puissante.
- La recherche par le sens n'utilise pas encore le texte des images ni les
  transcriptions (la recherche plein texte et l'assistant, si).
- AppImage et Flatpak : les fichiers de construction sont fournis
  (`packaging/appimage/build_appimage.sh`,
  `packaging/flatpak/io.github.nouhailler.Telegramor.yml`) mais n'ont pas
  encore été construits ni testés. Le paquet Debian reste la distribution
  officielle.
- Le PDF produit par Qt (pied de page et numéros de page depuis la 1.6) suit
  une mise en page plus simple que la page HTML imprimable : Qt ne sait pas
  garder un message entier sur une page (une ligne n'est jamais coupée, mais un
  long message peut se poursuivre sur la page suivante).
