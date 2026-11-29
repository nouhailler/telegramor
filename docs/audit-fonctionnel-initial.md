# Audit fonctionnel de Telegramor

Ce document contient deux audits :

- **Partie A** : audit de la version 1.5 (29 novembre 2026), préalable à la
  version 1.6. La mission d'évolution a été relancée alors que les versions
  1.3 à 1.5 en avaient déjà réalisé l'essentiel. Cet audit vérifie donc,
  dans le code, ce qui existe réellement, pour ne rien refaire.
- **Partie B** : audit initial de la version 1.2, conservé pour l'historique.

# Partie A — Audit de la version 1.5 (29 novembre 2026)

Réalisé sur le commit `b919b68` (branche `main`), avant toute modification.

## A.1 Synthèse

Telegramor 1.5 couvre déjà la quasi-totalité de la mission :

- recherche multicritère, notes, favoris, collections, fils, lecture ;
- doublons SHA-256, diagnostic, sauvegarde, exports ;
- statistiques comparatives, IA locale (Ollama), OCR et transcription ;
- CI GitHub Actions verte sur les cinq dernières exécutions.

Les manques réels sont peu nombreux, mais l'un d'eux touche la fiabilité :
**un tiers de la suite de tests n'est jamais exécuté en CI.**

## A.2 Analyse technique (état vérifié)

| Domaine | Constat |
|---|---|
| Volume | Environ 21 000 lignes Python (hors `.venv`), 183 fonctions de test dans 22 fichiers. |
| Architecture | Couches inchangées et respectées : `importer/` (sans Qt), `database/`, `services/` (testables sans Qt), `ui/`, `app/`. |
| Base SQLite | Schéma v5 (`PRAGMA user_version`), migrations append-only. v3 : données personnelles `user_*` liées par (conversation, identifiant Telegram) ; v4 : `message_embeddings` ; v5 : `media_texts` et index FTS. |
| Import | HTML et JSON (`result.json`), fusion, mise à jour d'une archive. Exports sources ouverts en lecture seule. |
| Recherche | FTS5 + filtres + historique + recherches enregistrées + mode « par le sens » (`services/semantic_search.py`, fournisseur Ollama). Les textes de médias (OCR, transcription) sont fusionnés dans la recherche plein texte. |
| `database/semantic.py` | Protocole `SemanticProvider`, **implémenté** par `services/semantic_search.py` depuis la 1.4. |
| Données personnelles | Tables séparées `user_*`, jamais incluses dans les exports de conversations (testé). Fenêtre unique *Mon espace*. |
| Médias | Empreintes SHA-256 non destructives, cache par chemin, taille et date ; option galerie *Masquer les fichiers identiques*. |
| Galerie | Onglets par type ; filtres conversation, expéditeur, année, ordre ; menu contextuel (message, collection, favori, occurrences). |
| Exports | HTML imprimable, PDF (Qt), Markdown, JSON ; portées conversation, période, recherche, favoris, collection ; dossier de preuve. |
| Paramètres | `QSettings` (INI) ; données personnelles en base. |
| Journaux | Aucun module `logging` : pas de journal disque, donc pas de fuite de contenu. |
| Dépendances | Contrôle au démarrage (terminal) et fenêtre *Composants installés*. |
| Paquet Debian | `packaging/build_deb.sh` ; données utilisateur jamais touchées. |
| AppImage, Flatpak | Fichiers fournis (`packaging/appimage`, `packaging/flatpak`, `packaging/linux`), jamais construits. |
| CI | `.github/workflows/ci.yml` : conteneur Debian 13, flake8 (règles F), compilation, pytest, `.deb` construit, vérifié, installé. |
| Tests locaux (référence avant intervention) | Voir § A.7. |

## A.3 Inventaire fonctionnel

| Fonctionnalité | État constaté (v1.5) | Décision |
|---|---|---|
| Recherche multicritère | Existante (texte, expression exacte, exclusion, expéditeur, conversation, archive, période, type, médias, liens, nom de fichier, réponses, historique, recherches enregistrées, surlignage, pagination) | Conserver |
| Recherche sémantique | Existante (Ollama local, facultative, index incrémental versionné par modèle) | Conserver |
| Favoris et épingles | Existants, distincts des épingles Telegram | Conserver |
| Annotations personnelles | Existantes, avec index FTS dédié | Conserver |
| Collections et albums | Existantes (messages et médias) | Conserver ; **compléter** la galerie (filtre collection) |
| Détection des doublons | Existante (messages, HTML, médias SHA-256) | Conserver |
| Transcription audio/vidéo | Existante (faster-whisper ou whisper.cpp, facultative) | Conserver |
| Navigation et marqueurs de lecture | Existants (repère, reprise Ctrl+R, aller à une date, jour et mois précédent/suivant) | **Compléter** : semaine précédente/suivante |
| Fils de discussion | Existants | Conserver |
| Exports et impression | Existants ; le PDF n'a ni pied de page ni numéros de page | **Compléter** le PDF |
| Statistiques avancées | Existantes (période, nuage de mots cliquable, n-grammes, mots exclus, CSV, PNG) | Conserver |
| Comparaisons statistiques | Existantes (normalisées par la durée) | Conserver |
| IA locale | Existante (assistant sourcé, frise, mesures) | Conserver |
| Diagnostic des archives | Existant | Conserver |
| Sauvegarde et restauration | Existantes (ZIP vérifié, chiffrement facultatif) | Conserver |
| Vérification des dépendances | Existante | Conserver |
| Vérification des mises à jour | Existante, désactivée par défaut | Conserver |
| Packaging alternatif | Partiel : fichiers fournis, non construits (outils absents) | Conserver, documenter honnêtement ; pas de construction possible ici |
| CI GitHub Actions | Existante, mais **56 tests ignorés** faute de fixture publiée | **Corriger** (P0) |
| Galerie enrichie | Partielle : ni recherche par nom de fichier, ni filtre favoris, collection ou fichiers introuvables dans la grille | **Compléter** |

## A.4 Anomalies identifiées

1. **Tests non exécutés en CI (P0).** 56 tests (parseur, base, recherche,
   statistiques, interface) dépendent de `tests/fixtures/reference/messages.html`,
   copie d'un export réel non publiée. En CI, ils sont convertis en
   « ignorés » : une régression dans ces domaines passerait inaperçue. Un
   57ᵉ test dépend d'un export réel dans `~/Téléchargements`.
2. **Actions GitHub obsolètes.** `actions/checkout@v4` et
   `actions/upload-artifact@v4` reposent sur Node.js 20, signalé déprécié par
   GitHub.
3. **Doublon technique dans le packaging.** `build_deb.sh` écrit son propre
   fichier `.desktop` (« exports HTML »), alors que `packaging/linux/` en
   fournit un à jour (« HTML ou JSON »), utilisé par l'AppImage et le Flatpak.
   Deux sources de vérité divergentes.
4. **PDF sans pagination visible.** Pas de numéro de page ni de rappel du
   titre, contrairement à la page HTML imprimable.
5. **Galerie incomplète** par rapport au besoin : on ne peut ni retrouver un
   fichier par son nom, ni afficher les médias favoris, ceux d'une
   collection ou les fichiers introuvables.
6. **Rapport final incohérent.** `docs/rapport-evolutions-fonctionnelles.md`
   est titré « version 1.3 » alors qu'il couvre la 1.5. Son tableau indique
   « Packaging alternatif : étude seulement » et « Recherche sémantique : non
   applicable » alors que ces éléments ont été livrés depuis.
7. Aucune anomalie bloquante dans l'import, l'affichage, la recherche ou les
   exports.

## A.5 Doublons à éviter

- **Galerie** : réutiliser `user_favorites` et `user_collection_items` (clé
  stable), dans la requête existante `_gallery_where`. Pas de nouvelle table
  ni de second écran.
- **Navigation** : étendre `neighbour_day` (unité « semaine »), sans
  nouveau mécanisme.
- **PDF** : conserver `QTextDocument` + `QPdfWriter`, sans nouvelle
  dépendance.
- **Fixture** : un seul fichier de référence, fictif, utilisé partout, au
  lieu d'un fichier réel ignoré.

## A.6 Feuille de route retenue (version 1.6)

| Priorité | Contenu |
|---|---|
| P0 | Fixture de référence fictive publiée : tous les tests exécutés en CI. Actions GitHub à jour. Fichier `.desktop` unique. |
| P1 | Galerie : recherche par nom de fichier, filtre « Favoris / collection / fichiers introuvables ». PDF paginé avec pied de page. |
| P2 | Navigation par semaine. |
| P3 | Rien de nouveau : IA, OCR et transcription existent ; leur validation réelle exige une machine plus puissante (7 Go de RAM ici, aucun modèle d'embeddings installé). |
| P4 | Rapport final corrigé, README, capture fictive de la galerie. |

## A.7 Risques de régression

- **Fixture fictive** : elle doit reproduire la structure du fichier réel
  (identifiants, dates, messages joints, réactions, médias, chemin de
  miniature incohérent) pour que les assertions gardent leur sens. Aucune
  assertion ne doit être affaiblie.
- **Galerie** : les nouveaux filtres doivent rester compatibles avec
  l'option *Masquer les fichiers identiques* (même filtres dans la
  sous-requête).
- **PDF** : la mise en page manuelle ne doit pas tronquer de contenu.
- **Paquet** : le nom du fichier `.desktop` installé reste inchangé
  (`telegram-archive-explorer.desktop`).

Tests de référence avant intervention (`.venv`, Debian 13) : 194 réussis, 1 ignoré
(9 min 48 s). Détails dans le rapport
final, complément 1.6.

# Partie B — Audit initial de la version 1.2 (27 novembre 2026)

Audit réalisé le 27 novembre 2026, avant toute évolution fonctionnelle, sur
le commit `e00cda2` (branche `main`).

### 1. Synthèse

Telegramor (Telegram Archive Explorer) est une application de bureau Python 3
et PySide6 (Qt 6). Elle importe les exports **HTML** de Telegram Desktop dans
une bibliothèque SQLite locale, avec un index plein texte FTS5. L'application
est solide sur son cœur de métier :

- import robuste et parallélisé ;
- fusion de plusieurs archives avec dédoublonnage des messages ;
- recherche multicritère rapide ;
- galerie, statistiques et chronologie ;
- copie de médias ;
- design system récent (v1.2).

Elle ne contient en revanche **aucune donnée personnelle propre à
l'utilisateur** : pas de favoris, de notes, de collections ni de marqueurs de
lecture en base. Elle n'a pas non plus d'export de conversations, de
sauvegarde, de diagnostic global ni d'intégration continue. Ces manques
définissent les priorités.

Volumétrie du code : environ 12 000 lignes Python, 9 fichiers de tests.

**Tests :**

- 117 fonctions de test, soit 129 cas avec les paramétrages.
- Résultat : 128 réussis et 1 ignoré, en 4 min 33 s dans `.venv`. Le test
  ignoré exige un export réel situé hors du dépôt.

### 2. Analyse technique

| Domaine | Constat |
|---|---|
| Architecture | Couches nettes : `importer/` (analyse HTML, sans Qt), `database/` (SQLite, dépôts, moteur de recherche), `services/` (statistiques, médias, copie, navigation), `ui/` (PySide6), `app/` (fenêtre principale, paramètres, design system). L'interface ne manipule jamais SQLite directement : elle passe par `LibraryRepository` et `SearchEngine`. |
| Dépendances | Obligatoires : `python3-pyside6.qtcore/qtgui/qtwidgets/qtsvg`, `python3-bs4`, `python3-lxml`. Facultatives : `python3-pyside6.qtmultimedia` et `qtmultimediawidgets` (lecteur vidéo intégré, détection déjà présente via `MULTIMEDIA_AVAILABLE`). Aucune dépendance réseau. |
| Base SQLite | Schéma versionné par `PRAGMA user_version`, migrations append-only dans `database/db_manager.py`. v1 : archives, conversations, participants, messages, médias, réactions, références, liens, FTS5 avec triggers. v2 : doublons inter-archives, `archive_files` (SHA-256 des HTML), alias de conversations. WAL activé, clés étrangères actives. |
| Import | Détection d'archives, analyse en 8 processus, raccordement (`_stitch`), assainissement du HTML, rapport d'import. Les exports originaux ne sont jamais modifiés (ouverture en lecture seule). |
| Recherche | FTS5 (`unicode61 remove_diacritics 2`) : mots, préfixes, « expression exacte », `-exclusion`. Filtres : conversation, archive, expéditeur, période, type de contenu, médias, liens, nom de fichier. Tri, pagination (`fetchMore`), surlignage insensible aux accents, compteur de résultats. |
| `database/semantic.py` | **Point d'extension seulement** : protocole `SemanticProvider` sans implémentation. Le moteur sait déjà consommer un fournisseur (`MODE_SEMANTIC`) ; un fournisseur factice est testé. |
| Relations | `reply_to_message_id` et `message_references` sont stockés. La citation est affichée dans la bulle et cliquable vers le message d'origine. Une cible absente est signalée (« absent de la bibliothèque »). |
| Médias | Chemins relatifs au fichier HTML, résolus à la lecture. Statut d'existence mis à jour (`refresh_media_status`). Miniatures décodées en arrière-plan. Visionneuse photo et lecteur vidéo facultatif. |
| Galerie | 6 onglets, filtres conversation / expéditeur / année, tri, pagination par 200, menu « aller au message », copie multiple (v1.1). |
| Statistiques | Tuiles, graphiques par mois, heure et jour, carte jour × heure, expéditeurs, médias, mots fréquents. Portée : bibliothèque, conversation ou expéditeur. Pas de filtre de période, de comparaison ni d'export. |
| Exports | Uniquement la **copie de fichiers médias** (`services/media_export.py`). Aucun export de conversation. |
| Paramètres | `QSettings` (fichier INI) : thème, zoom, panneau, tri, lecteur vidéo, nom de l'utilisateur, dernière conversation, **dernière position par conversation** (`last_seq`), dossiers récents, options de copie. |
| Erreurs et journaux | Messages d'erreur dans l'interface ; rapport d'import détaillé. Pas de module `logging` : aucun journal sur disque, donc aucun risque de fuite de contenu par les logs. |
| Tests | Parseur, import, base, bibliothèque, recherche, médias, copie, statistiques, interface hors écran (`QT_QPA_PLATFORM=offscreen`). Les données de test sont synthétiques (générateurs `tests/conftest.py`), sauf une fixture d'export réel ignorée par git. |
| Paquet Debian | `packaging/build_deb.sh` (dpkg-deb) : `/usr/lib/telegram-archive-explorer`, lanceur, `.desktop`, icône, dépendances déclarées. Les données utilisateur (`~/.local/share/…`, `~/.config/…`) ne sont jamais touchées par le paquet. |
| CI | **Aucune** (pas de dossier `.github/`). |

### 3. Inventaire fonctionnel

| Fonctionnalité | État constaté | Décision |
|---|---|---|
| Recherche multicritère | **Existante** (texte, expression, exclusion, conversation, archive, expéditeur, dates, type, médias, liens, fichier, pagination, surlignage, compteur, multi-archives) | **Compléter** : historique, recherches enregistrées, filtre « réponses » |
| Recherche sémantique | **Partielle** : protocole et branchement moteur, sans fournisseur | Reporter en P3 (voir § 6) ; conserver le point d'extension |
| Favoris et épingles | **Absents**. Les épingles Telegram sont des messages de service (« a épinglé… »), conservés tels quels. | **Créer** les favoris Telegramor, distincts des épingles Telegram |
| Annotations personnelles | **Absentes** | **Créer** (avec recherche) |
| Collections et albums | **Absents** | **Créer** |
| Détection des doublons | **Partielle** : doublons de *messages* entre archives (non destructif, `is_duplicate`) et empreintes SHA-256 des *fichiers HTML*. Rien pour les fichiers médias. | **Compléter** : SHA-256 des médias, regroupement, occurrences |
| Transcription audio/vidéo | **Absente** | Reporter en P3 |
| Navigation et marqueurs de lecture | **Partielle** : restauration de la dernière position par conversation (QSettings). Pas de marqueur « lu jusqu'ici » ni de reprise explicite. | **Compléter** en base SQLite |
| Fils de discussion | **Partiels** : citation cliquable vers le parent, sans vue des réponses ni du fil | **Compléter** : vue du fil (parents et réponses) |
| Exports et impression | **Partiels** : copie de médias uniquement | **Créer** l'export de conversations (HTML, Markdown, JSON, PDF) et l'impression |
| Statistiques avancées | **Existantes** (riches) | **Compléter** : période, n-grammes, clic sur un mot, export CSV et PNG |
| Comparaisons statistiques | **Absentes** | **Créer** (deux conversations ou deux périodes) |
| IA locale | **Absente** | Reporter en P3 |
| Diagnostic des archives | **Partiel** : vérification d'intégrité *par archive* (fichiers HTML modifiés ou manquants, médias absents) | **Compléter** : diagnostic global de la bibliothèque, avec rapport exportable |
| Sauvegarde et restauration | **Absentes** | **Créer** (API de sauvegarde SQLite, données personnelles, paramètres) |
| Vérification des dépendances | **Partielle** : Qt Multimedia détecté (menu grisé avec info-bulle) ; erreur brute si PySide6 manque | **Compléter** : écran de diagnostic avec commandes `apt` |
| Vérification des mises à jour | **Absente** | **Créer** (facultative, désactivée par défaut) |
| Packaging alternatif | **Absent** | Étude, reportée (voir § 6) |
| CI GitHub Actions | **Absente** | **Créer** (tests et construction du `.deb`) |

### 4. Anomalies identifiées

1. **Aucune intégration continue.** Une régression ne peut être détectée
   qu'à la main.
2. Si PySide6 manque, l'application s'arrête sur une trace Python
   incompréhensible.
3. La « dernière position » est stockée dans le fichier INI, indexée par
   identifiant de conversation. Elle n'est ni sauvegardable avec la base ni
   distinguée d'une notion de lecture.
4. Le test `test_real_export_media` dépend d'un dossier de l'utilisateur. Il
   est correctement ignoré, mais il est invisible en CI.
5. La durée de la suite de tests est longue (environ 4,5 min). Les tests de
   performance sur 100 000 messages sont acceptables mais à surveiller en CI.
6. Pas d'anomalie bloquante dans l'import, la recherche ou l'affichage.

### 5. Doublons techniques ou fonctionnels à éviter

- **Doublons.** Le dédoublonnage des médias doit compléter `is_duplicate`
  (messages) et `archive_files` (HTML), sans créer de troisième mécanisme
  pour les messages.
- **Intégrité.** Le diagnostic global doit réutiliser `verify_archive` et
  `IntegrityReport`, non les réécrire.
- **Copie de médias.** L'export de conversations est un service distinct
  (contenu des messages), mais l'option « inclure les médias » doit réutiliser
  la logique de nommage et de copie de `services/media_export.py`.
- **Recherche.** Recherches enregistrées et historique s'appuient sur
  `SearchQuery` (sérialisation), sans second moteur.
- **Navigation.** La reprise de lecture complète `NavigationHistory` et
  `last_seq` sans les remplacer : position d'affichage d'un côté, lecture la
  plus avancée de l'autre.

### 6. Priorités retenues

| Priorité | Contenu |
|---|---|
| P0 | CI GitHub Actions (tests et `.deb`), diagnostic des dépendances, migration v3 non destructive des données personnelles |
| P1 | Favoris, notes (recherchables), collections, diagnostic global, dédoublonnage SHA-256 des médias, sauvegarde et restauration, export de conversations et impression |
| P2 | Fils de discussion, marqueurs de lecture, compléments de recherche (historique, recherches enregistrées, filtre réponses), statistiques (période, n-grammes, comparaison, exports CSV et PNG) |
| P3 | Recherche sémantique, IA locale, transcription, AppImage et Flatpak : à n'engager qu'après consolidation, sinon reportés et documentés |
| P4 | Vérification des mises à jour, README, captures fictives |

### 7. Risques de régression

- **Migration v3.** Elle doit uniquement *ajouter* des tables, sans toucher
  aux tables importées. Elle doit être testée sur une base v2 existante.
- **Survie des données personnelles.** Elles doivent survivre à la
  réindexation ou à la suppression d'une archive. Elles ne doivent donc pas
  dépendre de `messages.id` (régénéré) mais d'une clé stable :
  (conversation, identifiant Telegram du message).
- **Performance.** L'affichage des bulles ne doit pas faire une requête par
  message pour les favoris et les notes : un chargement groupé par page est
  nécessaire.
- **Galerie.** Le masquage des doublons de médias ne doit pas cacher un
  média dont la seule autre occurrence est hors du filtre courant.
- **Interface.** Les menus et raccourcis existants doivent rester inchangés
  (comparaison automatique).

### 8. Recommandations d'architecture

1. **Séparer les données.** Les données personnelles vont dans des tables
   dédiées, préfixées `user_`. Elles sont liées par `(conversation_id,
   message_id)`, sans clé étrangère en cascade vers `messages`.
2. **Un service par fonction**, testable sans Qt : `services/personal_data.py`,
   `diagnostics.py`, `media_dedup.py`, `backup.py`, `conversation_export.py`,
   `dependencies.py`, `update_check.py`.
3. **Une seule fenêtre « Mon espace »** pour les favoris, les notes et les
   collections, plutôt que trois écrans.
4. **Des traitements longs en arrière-plan** (empreintes, diagnostic), avec
   annulation.
5. **Aucune sortie réseau** hors de la vérification des mises à jour,
   facultative et désactivée par défaut.
