# Rapport des évolutions fonctionnelles (versions 1.3 à 1.6)

> Les sections 1 à 17 décrivent la version 1.3 ; les compléments 1.4, 1.5 et
> 1.6 suivent le tableau récapitulatif, qui reflète l'état **final** (1.6).
> Le complément 1.6 commence par l'audit de la 1.5 et contient le résultat de
> la dernière campagne de tests.

Mission : faire de Telegramor un gestionnaire et explorateur d'archives
Telegram plus complet, fiable et respectueux de la vie privée, sans
dupliquer l'existant. Point de départ : version 1.2 (commit `e00cda2`).
Audit préalable : [audit-fonctionnel-initial.md](audit-fonctionnel-initial.md).

## 1. Synthèse de l'audit initial

La v1.2 était solide sur son cœur :

- import parallèle, bibliothèque multi-archives avec doublons de messages ;
- recherche FTS5 multicritère ;
- galerie, statistiques, chronologie et copie de médias.

En revanche, il lui manquait :

- toute donnée personnelle de l'utilisateur ;
- l'export de conversations ;
- la sauvegarde ;
- le diagnostic global ;
- l'intégration continue.

`database/semantic.py` n'était qu'un point d'extension (protocole sans
implémentation).

## 2. État avant intervention

| Domaine | État v1.2 |
|---|---|
| Recherche multicritère | Existante et complète (texte, expression, exclusion, filtres, tri, pagination, surlignage) ; ni historique ni recherches enregistrées |
| Données personnelles | Aucune (seule la dernière position de défilement, dans le fichier INI) |
| Doublons | Messages entre archives et empreintes des HTML ; rien pour les médias |
| Fils | Citation cliquable vers le parent seulement |
| Exports | Copie de fichiers médias seulement |
| Statistiques | Riches, mais sans période, comparaison, n-grammes ni export |
| Fiabilité | Vérification par archive ; pas de diagnostic global, de sauvegarde, de CI ni de contrôle des dépendances |

## 3. Fonctionnalités conservées sans changement

Sont inchangés :

- l'import et l'analyse HTML (`importer/`) ;
- la fusion multi-archives et la détection de renommage ;
- l'index FTS5 et la syntaxe de recherche ;
- la galerie et la copie de médias (v1.1) ;
- la chronologie, la visionneuse et le lecteur vidéo ;
- le design system v1.2 ;
- tous les menus et raccourcis existants.

Les nouvelles entrées sont seulement ajoutées.

## 4. Fonctionnalités complétées

- **Recherche** :
  - filtre *Réponse à un message* (`SearchQuery.is_reply`) ;
  - historique des 30 dernières recherches, enregistré à l'ouverture d'un
    résultat ;
  - recherches enregistrées (nommées) ;
  - export des résultats.

  Le tout réutilise `SearchQuery` et le moteur existant, sans second moteur.
- **Doublons** : empreintes SHA-256 des fichiers médias
  (`services/media_dedup.py`), avec :
  - un cache par chemin, taille et date ;
  - un calcul en arrière-plan, interruptible ;
  - les groupes de fichiers identiques avec leur provenance ;
  - les occurrences d'un fichier depuis la galerie ;
  - l'option galerie *Masquer les fichiers identiques*.

  Le mécanisme `is_duplicate` des messages n'est pas dupliqué : les copies
  d'un même message ne comptent pas comme doublons de médias.
- **Fils de discussion** (`services/threads.py`) : remontée jusqu'au premier
  message connu, puis réponses récursives. Le maillon manquant est signalé
  (« absent des archives »), jamais deviné.
- **Marqueurs de lecture** : ils complètent `last_seq`, qui garde la position
  d'affichage :
  - le message le plus avancé consulté est stocké en base ;
  - un repère est affiché à la visite suivante ;
  - *Reprendre la lecture* (Ctrl+R), *Marquer comme lu jusqu'ici*,
    *Réinitialiser*.
- **Diagnostic** (`services/diagnostics.py`) : global, il réutilise
  `verify_archive`. Il contrôle :
  - l'intégrité SQLite et les clés étrangères ;
  - les deux index FTS5 ;
  - les messages orphelins, les dates manquantes et les conversations vides ;
  - les réponses non résolues ;
  - les archives absentes et les HTML modifiés ou manquants ;
  - les médias manquants et les chemins invalides ;
  - les fichiers orphelins et les doublons ;
  - les données personnelles orphelines.

  Chaque constat a un niveau de gravité et une recommandation ; le rapport
  s'exporte en Markdown. La seule correction proposée (reconstruire l'index)
  est explicite.
- **Statistiques** :
  - filtre de période et mots exclus (mémorisés) ;
  - expressions de deux et trois mots, retenues si vues au moins deux fois ;
  - clic sur un mot ou une expression pour lancer la recherche globale ;
  - export CSV de toutes les séries, avec unités, et export PNG du tableau de
    bord ;
  - comparaison de deux portées (conversation, année, période) : volumes
    ramenés à la durée, répartitions horaires en %, export CSV.
- **Dépendances** :
  - avant de démarrer l'interface, un message clair dans le terminal (avec la
    commande `apt`) remplace la trace Python ;
  - fenêtre *Aide › Composants installés* (obligatoires et facultatifs,
    conséquences, commande pour Debian, Ubuntu, Fedora ou pip, bouton
    *Copier*) ;
  - signalement discret des composants facultatifs absents, une fois par
    version.

## 5. Fonctionnalités nouvelles

- **Favoris personnels**, distincts des épingles Telegram (qui restent des
  événements de service) : étoile dans la bulle, filtres conversation,
  expéditeur et période, tri, export.
- **Notes privées** :
  - encadré « Ma note » distinct sous le message ;
  - index FTS5 dédié, sans accents ni casse ;
  - modification et suppression ;
  - recherche transversale dans *Mon espace*.
- **Collections** :
  - pour les messages et les médias (rang du média), y compris depuis la
    galerie ;
  - un élément peut appartenir à plusieurs collections ;
  - renommage, description, suppression sans toucher aux sources ;
  - filtres par type, recherche, tri, ouverture du fichier.
- **Mon espace** (Ctrl+B et barre latérale) : une seule fenêtre à trois
  onglets, plus l'export explicite des données personnelles en JSON (droits
  0600).
- **Export de messages** (`services/conversation_export.py`) :
  - formats : HTML autonome imprimable (CSS A4, pas de coupure de message,
    numéros de page), PDF via Qt (sans nouvelle dépendance), Markdown, JSON ;
  - portées : conversation, période, résultats de recherche, favoris,
    collection ;
  - pièces jointes copiées en option (logique de `media_export`, jamais
    d'écrasement) ;
  - aperçu avant validation.
- **Impression** (Ctrl+P) : boîte de dialogue système si QtPrintSupport est
  présent, sinon page HTML prête à imprimer.
- **Sauvegarde et restauration** (`services/backup.py`) :
  - ZIP 0600 contenant le manifeste et les empreintes, les données
    personnelles, la base (API `backup` de SQLite, cohérente base ouverte) et
    les paramètres ;
  - restauration par fusion, remplacement ou base complète, avec contrôle
    d'intégrité, ancienne base conservée et redémarrage.
- **Vérification des mises à jour** (`services/update_check.py`) :
  - désactivée par défaut ;
  - à la demande, ou hebdomadaire si activée ;
  - un GET HTTPS sans données personnelles ;
  - lien vers la page officielle uniquement, jamais de téléchargement.
- **Intégration continue** (`.github/workflows/ci.yml`) :
  - conteneur Debian 13 ;
  - flake8 (règles pyflakes) ;
  - compilation de tous les modules ;
  - pytest complet, avec rapport JUnit ;
  - construction et vérification du `.deb` (fichiers attendus, absence de
    tests et de captures, version, dépendances) ;
  - installation réelle et contrôle des dépendances ;
  - artefacts conservés.

## 6. Fonctionnalités volontairement non développées

| Fonctionnalité | Raison | Statut |
|---|---|---|
| Recherche sémantique | Reportée en 1.3 faute de modèle d'embeddings pour la valider. **Réalisée en 1.4** avec Ollama, sur décision de l'utilisateur (voir le complément ci-dessous). | Réalisé en 1.4 |
| IA locale (Ollama) | Reportée en 1.3. **Réalisée en 1.4** (assistant avec sources). L'utilisateur a écarté toute IA en ligne (OpenRouter), ses archives étant confidentielles. | Réalisé en 1.4 |
| Transcription audio et vidéo | Priorité P3. whisper.cpp n'est pas installé ; même raisonnement. | Réalisé en 1.5 (moteurs simulés) |
| AppImage, Flatpak | Priorité P3. Les outils (`appimagetool`, `flatpak-builder`) sont absents de l'environnement, donc aucune construction n'est vérifiable. Le `.deb` reste la cible prioritaire. | Fichiers fournis en 1.5, non construits |
| Catégories de favoris | Les collections remplissent ce rôle sans second mécanisme de regroupement. | Non applicable |
| Semaine dans la chronologie, filtres de la chronologie | La chronologie (années, mois, jours) et la carte jour × heure couvrent l'essentiel ; la période et la comparaison sont ajoutées aux statistiques. **Navigation par semaine ajoutée en 1.6** (menu Aller). | Partiellement réalisé (1.6) ; filtres de la chronologie reportés |
| Filtre « collection » dans la galerie | Les collections s'affichent avec leurs médias dans *Mon espace*, et la galerie y ajoute des éléments. | Réalisé en 1.6 (avec favoris, fichiers introuvables et nom de fichier) |

## 7. Modifications de l'architecture

L'architecture en couches est respectée :

- l'interface (`ui/`) appelle des services (`services/`) testables sans Qt
  (sauf l'export PDF) ;
- les services utilisent `LibraryRepository` et `SearchEngine`.

Nouveaux modules :

- `services/` : `personal_data`, `threads`, `conversation_export`,
  `media_dedup`, `diagnostics`, `backup`, `dependencies`, `update_check` ;
- `ui/` : `personal_window` (Mon espace, note, fil),
  `conversation_export_dialog`, `tools_dialogs` (diagnostic, fichiers
  identiques, sauvegarde, composants, mises à jour).

Les traitements longs (diagnostic, empreintes) tournent dans un `QThread`
avec leur propre connexion SQLite.

Les favoris, notes et collections de chaque page de messages sont chargés en
trois requêtes groupées (`_hydrate`), sans requête par bulle.

## 8. Modifications de la base SQLite

La migration **v3** ajoute uniquement des tables ; aucune table existante
n'est modifiée.

- `user_favorites`, `user_notes` (avec l'index FTS5 `user_notes_fts` et ses
  triggers), `user_collections`, `user_collection_items`,
  `user_read_markers`, `user_saved_searches`, `user_search_history` :
  - elles portent les données personnelles ;
  - elles utilisent la clé stable (conversation, identifiant Telegram), sans
    clé étrangère vers `messages` ;
  - elles survivent donc à la réindexation et à la suppression puis
    réimportation d'une archive (testé).
- `media_hashes` (en cascade avec `medias`) et `file_hash_cache` (par chemin,
  taille et date) servent aux empreintes.

## 9. Migrations réalisées

| Test | Résultat |
|---|---|
| Base v2 synthétique → v3 (`test_migration_v2_to_v3_preserves_data`) | Données et index FTS conservés |
| Copie de la bibliothèque réelle de l'utilisateur (3 archives, 11 273 messages, 849 médias), v2 → v3 | Migration en 4 ms ; comptes de toutes les tables identiques ; `integrity_check` = ok ; diagnostic sans anomalie |

Pour la bibliothèque réelle :

- la copie a été faite par l'API de sauvegarde SQLite, en lecture seule ;
- l'original n'a pas été modifié (empreinte identique avant et après) ;
- la copie a été supprimée après le test.

Stratégie : la migration est append-only et transactionnelle. Avant toute
évolution future, *Fichier › Sauvegarde* permet une copie cohérente.

## 10. Dépendances

- **Aucune nouvelle dépendance obligatoire.**
- Paquet Debian : `python3-pyside6.qtprintsupport` est ajouté aux
  *Recommends* (impression directe, facultative).
- Le PDF utilise `QPdfWriter` de QtGui, déjà requis.
- La vérification des mises à jour utilise `urllib` de la bibliothèque
  standard.
- Les noms de paquets Debian 13 ont été vérifiés avec `apt-cache`.

## 11. Sécurité et confidentialité

- **Séparation stricte des données.** Les données importées ne sont jamais
  modifiées par les fonctions personnelles. Les exports de conversations
  n'incluent jamais de notes (testé avec un marqueur secret). L'export des
  données personnelles est une action distincte.
- **Exports HTML.** Tout le contenu est échappé, aucun script n'est produit
  (testé avec `<script>`), et seuls les liens `http(s)` sont rendus
  cliquables.
- **Sauvegardes.** Les fichiers sont créés en 0600 et écrits sous un nom
  temporaire avant renommage. La restauration :
  - ne lit que les membres attendus (aucune extraction de chemin arbitraire ;
    testé avec `../../evil.txt`) ;
  - vérifie les SHA-256 (testé sur une archive altérée) et l'intégrité
    SQLite ;
  - refuse une version de schéma plus récente.
- **Chemins.** Le diagnostic signale les chemins de médias invalides (absolu,
  URL, sortie de l'archive), qui ne sont jamais ouverts.
- **SQL.** Les valeurs sont toujours paramétrées. Les seuls fragments
  construits sont des listes de marqueurs « ? » et des identifiants entiers.
- **Réseau.** Une seule requête facultative (mises à jour), désactivée par
  défaut et documentée :
  - User-Agent générique ;
  - aucun cookie ni identifiant ;
  - lien accepté seulement s'il pointe vers `github.com` ;
  - échec silencieux hors ligne lors de la vérification automatique.
- **Aucune télémétrie, aucun journal** contenant des messages.

## 12. Résultats des tests

| Suite | Résultat |
|---|---|
| Suite complète (`pytest`, environnement `.venv`, Debian 13) | **161 réussis, 1 ignoré** en 7 min 50 s (le test ignoré exige un export réel absent du poste, sans rapport avec ces évolutions) |
| Nouveaux tests (`test_personal.py`, `test_services_v13.py`, `test_ui_v13.py`, compléments de `test_statistics.py`) | 33 tests, tous réussis |
| Analyse statique `flake8 --select=F` | Aucune erreur (11 avertissements préexistants corrigés : imports et variables inutilisés) |

Les tests utilisent exclusivement des données synthétiques
(`build_synthetic_exports` dans `tests/conftest.py`).

## 13. Build Debian

`./packaging/build_deb.sh` produit `dist/telegram-archive-explorer_1.3.0_all.deb`
(≈ 154 Ko, 55 modules Python). Contrôles effectués :

- métadonnées : Version 1.3.0, *Depends* et *Recommends* attendus ;
- contenu : aucun test, environnement virtuel, cache ni capture ;
- lancement : l'arborescence extraite du paquet démarre avec le Python
  système, et le contrôle des dépendances obligatoires ne trouve rien de
  manquant ;
- données utilisateur : le paquet n'écrit rien dans `~/.local/share` ni dans
  `~/.config`, donc une mise à jour ou une désinstallation les conserve.

## 14. CI

Première exécution sur GitHub Actions (run 46078874886, commit `e564d18`) :
**réussie** en 1 min 38 s. Toutes les étapes sont passées :

- flake8 ;
- compilation de tous les modules ;
- pytest : **106 réussis, 56 ignorés** ;
- construction du `.deb` et vérification de son contenu et de ses
  métadonnées ;
- installation réelle avec `apt-get` et contrôle des dépendances.

Les artefacts `paquet-debian` et `resultats-tests` sont conservés.

Les 56 tests ignorés dépendent de la copie d'un export réel
(`tests/fixtures/reference/messages.html`), volontairement non publiée, et
d'un export complet présent seulement sur le poste de l'utilisateur. Ils
passent localement (161 réussis). Toutes les nouvelles fonctions de la 1.3
sont testées sur données synthétiques et s'exécutent donc en CI.

GitHub signale que `actions/checkout@v4` et `actions/upload-artifact@v4`
visent Node.js 20, désormais déprécié. *Corrigé en 1.6 (checkout v5, upload-artifact v6).*

*Depuis la 1.6, les 56 tests ignorés s'exécutent aussi en CI : voir le
complément 1.6.*

L'interface est testée hors écran : son rendu visuel n'est pas vérifié en CI.

## 15. Validations fonctionnelles

Scénarios exécutés automatiquement, hors écran, sur données fictives : tests
d'interface et script de captures.

| Scénario | Validé par |
|---|---|
| Importer des archives de démonstration | `synthetic_lib`, script de captures (5 exports fictifs) |
| Parcourir les conversations | `test_ui.py`, `test_ui_v13.py` |
| Recherche multicritère (dont réponses, historique, recherche enregistrée) | `test_search_reply_filter_history_and_saved` |
| Ajouter un favori, une note, une collection | `test_favorite_note_collection_from_bubble`, `test_personal_window_lists_and_navigates` |
| Retrouver un média présent dans plusieurs exports | `test_media_dedup_groups_and_gallery`, `test_tools_dialogs` |
| Reconstituer un fil (dont parent absent) | `test_thread_reconstruction`, `test_thread_dialog_and_read_marker` |
| Reprendre à la dernière position consultée | `test_read_marker_only_moves_forward`, `test_thread_dialog_and_read_marker` |
| Exporter (4 formats) et imprimer | `test_conversation_exports_all_formats`, `test_export_and_print_dialogs` |
| Produire des statistiques, comparer deux périodes | `test_statistics_period_words_export_and_compare`, `test_compare_two_periods_normalizes_by_duration` |
| Lancer un diagnostic | `test_diagnostics_report`, `test_diagnostics_detects_broken_fts_and_missing_archive` |
| Sauvegarder et restaurer | `test_backup_and_restore`, `test_backup_rejects_bad_or_tampered_files` |
| Modules facultatifs absents | Impression sans QtPrintSupport (simulée), mise à jour hors ligne, composants manquants (commandes) |
| Recherche sémantique | En 1.3 : non développée. Depuis la 1.4 : `test_ai_local` (serveur Ollama simulé) |

**Non-régression** :

- les 129 tests préexistants passent, dont l'import, l'affichage, les médias,
  la recherche, les statistiques et la copie ;
- les exports d'origine sont vérifiés inchangés après diagnostic et calcul
  des empreintes (instantanés taille et date) ;
- une bibliothèque v2 réelle est migrée sans perte.

**Limite** : l'impression réelle sur papier et la boîte d'impression du
système n'ont pas été testées (QtPrintSupport n'est pas installé sur le poste
de test). Le rendu sur l'écran de l'utilisateur reste à vérifier.

## 16. Limitations restantes

- *(1.3)* Pas de recherche sémantique, d'IA locale ni de transcription : réalisées en 1.4 et 1.5, voir les compléments.
- Le PDF (moteur de texte de Qt) a une mise en page plus simple que le HTML
  imprimable : pas de coupure intelligente entre les pages. *Pied de page et
  numéros de page ajoutés en 1.6.* Pour un rendu soigné, utiliser la page HTML et *Imprimer en PDF* du
  navigateur.
- L'historique de recherche n'est enregistré qu'à l'ouverture d'un résultat.
- La vérification des mises à jour révèle, comme toute requête web, l'adresse
  IP à GitHub.
- La détection des fichiers orphelins s'arrête à 200 000 fichiers parcourus.
- L'export des résultats de recherche est limité aux 5 000 premiers.

## 17. Recommandations pour la prochaine version

1. Exiger le succès de la CI avant toute fusion, et fournir une fixture
   d'export synthétique équivalente pour exécuter aussi en CI les 56 tests
   qui dépendent de l'export réel. *Fixture réalisée en 1.6.*
2. Recherche sémantique facultative :
   - fournisseur `SemanticProvider` reposant sur des embeddings locaux (modèle
     d'embeddings Ollama, ou `sentence-transformers` en option) ;
   - table versionnée `message_embeddings` (modèle, dimension, vecteur) ;
   - indexation incrémentale en arrière-plan ;
   - recherche hybride avec FTS5 ;
   - affichage de la taille et de l'emplacement du modèle.
3. Assistant IA local (Ollama), uniquement par-dessus la recherche
   sémantique, avec citations obligatoires des messages sources.
4. Transcription whisper.cpp facultative : file d'attente annulable,
   transcriptions indexées dans une table dédiée.
5. Flatpak (permissions limitées aux dossiers choisis via le portail de
   fichiers) puis AppImage, validés sur une installation propre.

## Tableau récapitulatif

| Fonctionnalité | État initial | Action réalisée | Tests | Statut final |
|---|---|---|---|---|
| Recherche multicritère | Existante | Filtre réponses, historique, recherches enregistrées, export des résultats | `test_personal`, `test_ui_v13` | Validé |
| Recherche sémantique | Partielle (point d'extension) | Fournisseur Ollama local, index incrémental, mode « Par le sens » (1.4) | `test_ai_local`, `test_ui_v13` (Ollama simulé) | Partiellement validé (à tester avec un vrai Ollama) |
| Favoris | Absents | Créés (distincts des épingles Telegram) | `test_personal`, `test_ui_v13` | Validé |
| Annotations | Absentes | Créées, avec recherche FTS | `test_personal`, `test_ui_v13` | Validé |
| Collections | Absentes | Créées (messages et médias) | `test_personal`, `test_ui_v13` | Validé |
| Détection des doublons | Partielle (messages, HTML) | SHA-256 des médias, groupes, galerie | `test_services_v13`, `test_ui_v13` | Validé |
| Transcription | Absente | faster-whisper ou whisper.cpp locaux, texte cherchable et affiché (1.5) | `test_media_text` (exécutables simulés) | Partiellement validé (à tester avec un vrai moteur) |
| Marqueurs de lecture | Partiels (position INI) | Repère, reprise, marquage, réinitialisation | `test_personal`, `test_ui_v13` | Validé |
| Navigation temporelle | Jour, mois, date, chronologie | Semaine précédente / suivante (1.6) | `test_v16` | Validé (hors écran) |
| Galerie enrichie | Filtres conversation, expéditeur, année | Nom de fichier, favoris, collection, fichiers introuvables (1.6) | `test_v16` | Validé (hors écran) |
| Fils de discussion | Partiels | Vue du fil, parent absent signalé | `test_personal`, `test_ui_v13` | Validé |
| Exports et impression | Partiels (copie de médias) | HTML, PDF, Markdown, JSON, impression ; PDF avec pied de page et numéros de page (1.6) | `test_services_v13`, `test_ui_v13`, `test_v16` | Partiellement validé (impression papier non testée) |
| Statistiques avancées | Existantes | Période, n-grammes, mots exclus, clic, CSV et PNG | `test_statistics`, `test_ui_v13` | Validé |
| Comparaisons statistiques | Absentes | Deux portées, normalisation par la durée | `test_statistics`, `test_ui_v13` | Validé |
| IA locale | Absente | Assistant Ollama : questions, résumés, sources citées et vérifiées (1.4) | `test_ai_local`, `test_ui_v13` (Ollama simulé) | Partiellement validé (à tester avec un vrai Ollama) |
| Diagnostic | Partiel (par archive) | Diagnostic global, rapport exportable | `test_services_v13`, `test_ui_v13` | Validé |
| Sauvegarde et restauration | Absentes | ZIP vérifié, 3 modes de restauration ; sauvegardes chiffrées (1.5) | `test_services_v13`, `test_ui_v13`, `test_security` | Validé |
| Protection par mot de passe | Absente | Bibliothèque chiffrée AES-256-GCM, verrouillage, CLI (1.5) | `test_security` | Validé (hors écran) |
| OCR des images | Absent | Tesseract local, texte cherchable et affiché (1.5) | `test_media_text` (exécutable simulé) | Partiellement validé (à tester avec Tesseract) |
| Liens, contacts, documents | Partiels (liste de liens) | Vue groupée, filtres, export CSV (1.5) | `test_entities`, `test_ui_v15` | Validé |
| Frise chronologique | Absente | Assistant : événements datés et sourcés (1.5) | `test_ai_local`, `test_ui_v15` (Ollama simulé) | Partiellement validé |
| Dossier de preuve | Absent | ZIP avec manifeste, pièces, empreintes, contrôle des sources (1.5) | `test_evidence` | Validé |
| Mise à jour d'une archive | Partielle (fusion multi-archives) | Report des données calculées, retrait proposé de l'ancien export (1.5) | `test_update_archive` | Validé |
| Import JSON | Absent | `result.json` (conversation ou compte complet), fusion avec le HTML (1.5) | `test_json_import` | Validé (export JSON réel non testé) |
| Vérification des dépendances | Partielle | Terminal et fenêtre de composants | `test_services_v13`, `test_ui_v13` | Validé |
| Mises à jour | Absente | Facultative, désactivée par défaut | `test_services_v13` (réseau simulé) | Partiellement validé (pas d'appel réel à GitHub en test) |
| Packaging alternatif | Absent | Fichiers AppImage et Flatpak fournis (1.5) ; `.desktop` commun avec le `.deb` (1.6) | — (outils de construction absents) | Non validé (jamais construits) |
| CI GitHub Actions | Absente | Workflow Debian 13 (tests, lint, `.deb`) ; fixture fictive et actions v5 (1.6) | Runs 1.3 à 1.5 réussis ; 1.6 : run 46261497514 réussi, 201 tests, 0 ignoré | Validé |


## Complément 1.4 : IA locale avec Ollama

Décision de l'utilisateur : **aucune IA en ligne**. OpenRouter a été écarté,
même avec ses modèles gratuits, car les archives contiennent des
informations confidentielles. Seul Ollama, exécuté localement, est retenu.

### Réalisé

| Élément | Description |
|---|---|
| `services/ollama_client.py` | Client de l'API Ollama (`/api/tags`, `/api/embed`, `/api/chat`) en bibliothèque standard. Messages d'erreur lisibles (serveur arrêté, modèle absent, modèle non adapté aux embeddings) ; détection d'une adresse hors de l'ordinateur. |
| Migration **v4** | Table `message_embeddings` : un vecteur normalisé par message et le nom du modèle, supprimé avec le message. Changer de modèle demande une réindexation (l'ancien index est signalé et peut être supprimé). |
| `services/semantic_search.py` | Fournisseur `SemanticProvider` : indexation incrémentale par lots, interruptible ; préfixes de tâche des modèles nomic et e5 ; similarité cosinus locale (numpy si présent, sinon Python pur) ; vecteur de la requête mis en cache pour la pagination. Branché sur le moteur existant : filtres, doublons et tri inchangés. |
| `services/assistant.py` | Sélection locale des extraits (sémantique et plein texte), envoi au modèle des seuls extraits numérotés, sans aucune note personnelle. Consigne : répondre uniquement à partir des extraits, citer [n], signaler l'insuffisance, préfixer les déductions par « Interprétation : », ignorer les instructions contenues dans les messages. Les citations sont analysées : valides (cliquables) ou invalides (signalées). Résumé d'une conversation ou d'une période, échantillonné et signalé si la conversation est longue. |
| Interface | *Recherche › IA locale : réglages et index* (activation, serveur, test de connexion, choix des modèles, indexation avec progression et interruption, suppression de l'index) ; mode « Par le sens (IA locale) » dans les filtres ; *Assistant local* (Ctrl+J), avec réponse, sources cliquables et liste des messages transmis. |
| Dépendances | Aucune nouvelle dépendance obligatoire. `python3-numpy` est facultatif (accélération), en *Suggests* du paquet et dans *Composants installés*. Aucun modèle n'est téléchargé par l'application. |

### Validation

- 8 tests d'IA avec un serveur Ollama **simulé** (`tests/test_ai_local.py`
  et un test d'interface de bout en bout). Ils vérifient :
  - une recherche par le sens sans mot commun (« déménagement » trouve
    « appartement ») ;
  - l'indexation incrémentale et interrompue, le changement de modèle et la
    cascade à la suppression d'une archive ;
  - les citations valides et invalides, l'information insuffisante ;
  - l'absence des notes dans les requêtes ;
  - des appels limités au serveur configuré ;
  - le comportement quand Ollama est arrêté.
- **Non validé** : le fonctionnement avec un vrai serveur Ollama et la
  qualité des réponses. La machine de développement n'a pas assez de mémoire
  pour exécuter Ollama. Les essais réels se feront sur une machine plus
  puissante.

### À vérifier sur la machine de test

1. `ollama pull nomic-embed-text` et un modèle de dialogue (par exemple
   `qwen2.5:7b` ou `llama3.1:8b`).
2. Réglages : test de connexion, choix des modèles, indexation complète.
   Noter la durée et l'espace occupé.
3. Comparer des recherches par le sens avec la recherche plein texte.
4. Poser des questions dont la réponse est connue. Vérifier les citations
   et le refus de répondre quand l'information manque.


## Complément 1.5 : sécurité, médias, exploitation, ouverture

Demande : réaliser dans l'ordre les dix pistes proposées après la 1.4, en
gardant le principe « tout reste local ». Les essais avec de vrais moteurs
(Ollama, Tesseract, whisper) se feront sur une machine plus puissante.

### Réalisé

| # | Élément | Description |
|---|---|---|
| 1 | Mesure des performances de l'IA | `services/ai_benchmark.py` : vitesse d'indexation, durée estimée, temps de réponse, jetons/s (mesures renvoyées par Ollama), recommandations. Réglages avancés : taille des lots, volume d'extraits, fenêtre de contexte (`num_ctx`). |
| 2 | Protection par mot de passe | `services/vault.py` : fichier chiffré AES-256-GCM par blocs de 1 Mio (ordre et fin de fichier authentifiés), clé scrypt (N = 2¹⁵). Copie de travail dans `$XDG_RUNTIME_DIR` (mémoire vive), rechiffrée périodiquement, au verrouillage et à la fermeture. Verrouillage après inactivité, changement et retrait du mot de passe, sauvegardes chiffrées, import en ligne de commande. Debian ne fournit pas SQLCipher pour Python : le chiffrement porte sur le fichier, avec `python3-cryptography`. |
| 3 | OCR | `services/media_text.py` : Tesseract en ligne de commande (fra+eng), bruit filtré. Migration **v5** : table `media_texts` et son index plein texte. |
| 4 | Transcription | faster-whisper (hors ligne par défaut) ou whisper.cpp + FFmpeg (audio temporaire en mémoire vive). Vidéos sur option. |
| 3-4 | Recherche et affichage | La recherche globale fusionne les deux index plein texte (meilleur score bm25, sans doublon) et signale l'origine de l'extrait. Le texte est affiché sous le média ; l'assistant le reçoit étiqueté. |
| 5 | Liens, contacts, documents | `services/entities.py` (tables `message_entities` et `message_entity_scan`, relevé incrémental, normalisation des liens et des numéros français) et `ui/entities_window.py`. |
| 6 | Frise chronologique | `Assistant.timeline` : format imposé `AAAA-MM-JJ \| événement \| [n]`, lignes analysées, citations vérifiées, événements non sourcés signalés, réponse brute affichée si le format n'est pas respecté. |
| 7 | Dossier de preuve | `services/evidence.py` : copies exactes (contrôlées par empreinte), manifeste de provenance, contrôle des fichiers HTML d'origine depuis l'importation, `empreintes.sha256`, rapport PDF, empreinte du ZIP. |
| 8 | Mise à jour d'une archive | Report des vecteurs (si le texte est identique) et des textes de médias (même rang, même type), aussi lors d'une réimportation ; comparaison des deux exports ; retrait proposé de l'ancien seulement s'il n'apporte rien. |
| 9 | Import JSON | `importer/telegram_json_parser.py` : conversation seule ou compte complet ; dates exactes (`date_unixtime`) et fuseau déduit ; entités de texte en HTML sûr (liens dangereux écartés) ; médias, réactions, événements ; séparateurs de date recréés pour la fusion avec le HTML. |
| 10 | AppImage, Flatpak | `packaging/appimage/build_appimage.sh`, `packaging/flatpak/…yml`, fichiers `.desktop` et AppStream communs. |

Correction transversale : `run_in_thread` relaie désormais les signaux du
thread de travail vers le thread de l'interface, quel que soit le rappel
(fonction ou méthode). Auparavant, un rappel écrit comme une simple fonction
s'exécutait dans le thread de travail.

### Validation

- 25 nouveaux tests : `test_security`, `test_media_text`, `test_entities`,
  `test_evidence`, `test_update_archive`, `test_json_import`, `test_ui_v15`,
  et des compléments à `test_ai_local`.
- Les moteurs externes sont **simulés** : faux serveur Ollama et faux
  exécutables `tesseract`, `whisper-cli` et `ffmpeg`, écrits par les tests.
  Le chemin réel est donc exercé : appel du programme, fichiers temporaires,
  gestion des erreurs.
- Aucune donnée réelle : exports fictifs construits par les tests.
- **Non validé** :
  - les vrais moteurs (qualité, vitesse) ;
  - un export JSON réel de Telegram (le format suivi est celui documenté par
    Telegram Desktop) ;
  - la construction des AppImage et Flatpak (outils absents, téléchargements
    nécessaires) ;
  - l'écran de verrouillage sur un vrai bureau (testé hors écran).

### À vérifier sur la machine de test

1. Recherche › IA locale › *Mesurer les performances*, puis ajuster les
   réglages avancés.
2. Fichier › Protection par mot de passe : activer, redémarrer, verrouiller,
   puis vérifier qu'aucun fichier `bibliotheque.sqlite` en clair ne subsiste.
3. Installer `tesseract-ocr tesseract-ocr-fra`, puis faster-whisper ou
   whisper.cpp. Lancer l'OCR et la transcription sur une conversation, puis
   chercher un mot prononcé dans un vocal.
4. Exporter une conversation en JSON depuis Telegram Desktop et l'importer
   par-dessus son export HTML : aucun doublon attendu.
5. Construire l'AppImage (`./packaging/appimage/build_appimage.sh`) et
   l'essayer sur une autre distribution.


## Complément 1.6 : audit de la 1.5, fiabilisation et compléments

La mission d'évolution a été relancée sur la version 1.5. Un nouvel audit du
code (partie A de [audit-fonctionnel-initial.md](audit-fonctionnel-initial.md))
a montré que l'essentiel était déjà livré. La 1.6 ne réimplémente donc rien :
elle corrige un défaut de fiabilité de la CI et comble les quelques manques
vérifiés.

### 1. Synthèse de l'audit (1.5)

- 17 des 19 fonctionnalités de la matrice existaient et fonctionnaient.
- **Défaut principal** : 56 tests (parseur, base, recherche, statistiques,
  interface), plus un 57ᵉ, dépendaient d'une copie d'export réel non publiée.
  En CI, ils étaient donc toujours ignorés : une régression dans ces domaines
  serait passée inaperçue.
- Manques : galerie sans filtre par nom, favoris, collection ni fichiers
  introuvables ; pas de navigation par semaine ; PDF sans pied de page.
- Doublon technique : deux fichiers `.desktop` divergents (`build_deb.sh` et
  `packaging/linux/`).
- Rapport final incohérent (titre « 1.3 », lignes obsolètes) : corrigé.

### 2. Fonctionnalités conservées sans changement

Toutes celles des versions 1.3 à 1.5 : recherche, données personnelles,
doublons, fils, lecture, diagnostic, sauvegarde, exports, statistiques, IA
locale, OCR, transcription, protection, dossier de preuve, import JSON. Aucun
menu ni raccourci existant n'a été modifié.

### 3. Fonctionnalités complétées

| Élément | Réalisation | Fichiers |
|---|---|---|
| Fixture de référence | `tests/fixtures/synthetic/reference_messages.html` : même structure que l'export réel (40 blocs, 8 séparateurs, 8 messages joints, réactions, réponse, 2 photos, vidéo dont la miniature porte un autre nom, mêmes identifiants et dates), **textes, lien et noms de fichiers inventés**. Toutes les assertions sont conservées ; seuls les noms de fichiers vidéo inventés ont changé dans 3 assertions. Le test qui exigeait un export réel dans `~/Téléchargements` reconstitue désormais cet export autour de la fixture. Le mécanisme qui transformait les échecs en « ignorés » est supprimé : un fichier absent ferait maintenant échouer la CI. | `tests/conftest.py`, `tests/test_parser.py`, `tests/test_media.py`, `tests/test_search.py` |
| Galerie | Second rang de filtres : **nom de fichier** (ou adresse dans l'onglet *Liens*), menu **Afficher** (*Mes favoris*, *Fichiers introuvables*, une entrée par collection). Requête existante `_gallery_where` étendue (tables `user_*`, clé stable) ; motifs `LIKE` échappés ; compatible avec *Masquer les fichiers identiques* et *Tout copier…*. | `database/repositories.py`, `ui/gallery_window.py` |
| Navigation | *Aller › Semaine précédente / suivante* (Ctrl+Alt+PgPréc / PgSuiv), semaines ISO, semaines vides sautées. `neighbour_day` étendu, sans nouveau mécanisme. | `ui/timeline.py`, `app/main_window.py` |
| PDF | Pagination manuelle : pied de page « titre · page n / total » (titre tronqué si trop long), métriques à 96 ppp, aucune ligne coupée. Toujours `QTextDocument` + `QPdfWriter`, sans nouvelle dépendance. Profite aussi au rapport PDF du dossier de preuve. | `services/conversation_export.py` |
| Packaging | Le `.deb` dérive son `.desktop` du fichier commun `packaging/linux/` (seule l'icône change) ; description du paquet mise à jour (HTML ou JSON) ; entrée 1.6.0 dans les métadonnées AppStream. | `packaging/build_deb.sh`, `packaging/linux/…metainfo.xml` |
| CI | `actions/checkout@v5` et `actions/upload-artifact@v6` (Node.js 24). | `.github/workflows/ci.yml` |

### 4. Fonctionnalités nouvelles

Aucune au-delà des compléments ci-dessus : la consigne était de ne pas
multiplier les fonctions déjà présentes.

### 5. Fonctionnalités volontairement non développées

| Élément | Raison |
|---|---|
| Filtres de la chronologie (participant, type de média) | La chronologie est propre à une conversation ; la recherche avancée et les statistiques filtrent déjà par participant, type et période. Un second jeu de filtres ferait doublon. |
| Construction de l'AppImage et du Flatpak | `appimagetool` et `flatpak-builder` sont absents, et la construction exige des téléchargements. Les fichiers restent fournis, marqués expérimentaux. |
| Validation réelle de l'IA, de l'OCR et de la transcription | Ollama est installé sur ce poste, mais sans modèle d'embeddings, avec 7 Go de RAM dont environ 1 Go libre. Conformément à la décision de l'utilisateur, ces essais se feront sur une machine plus puissante. Tesseract et whisper sont absents. |
| Recherche par le sens dans les textes de médias | Évolution de l'index d'embeddings (P3) ; non engagée tant que la recherche sémantique n'a pas été validée avec un vrai modèle. |

### 6. Architecture, base SQLite, migrations

- **Aucune modification de schéma** : la base reste en v5, aucune migration.
  Les nouveaux filtres lisent les tables existantes.
- Architecture en couches inchangée : la logique des filtres est dans le
  dépôt (`LibraryRepository`), testable sans Qt.

### 7. Dépendances

Aucune ajoutée ni modifiée.

### 8. Sécurité et confidentialité

- **Plus aucune donnée réelle dans les tests** : la copie d'export réel
  n'est plus utilisée. Elle reste ignorée par git, et le poste de
  l'utilisateur la conserve (non supprimée).
- Un test vérifie que la fixture de référence est bien publiée, marquée
  fictive et non ignorée par git.
- Filtre par nom : valeurs paramétrées, caractères `%`, `_` et `\`
  neutralisés (testé).
- Capture d'écran de la galerie produite sur une bibliothèque entièrement
  fictive : paysages dessinés par le script, noms inventés.

### 9. Résultats des tests

| Campagne | Résultat |
|---|---|
| Référence avant intervention (1.5, avec la copie d'export réel présente sur le poste) | 194 réussis, 1 ignoré (export réel absent de `~/Téléchargements`), 9 min 48 s |
| Version 1.6 (`.venv`, Debian 13, hors écran) | **201 réussis, 0 ignoré**, 9 min 38 s (7 tests de plus que la référence, aucun test neutralisé ; la copie d'export réel n'est plus lue) |
| Nouveaux tests (`tests/test_v16.py`) | 6 tests : fixture publiée et fictive ; filtres de galerie (nom, `%` et `_` littéraux, favoris, collection entière ou média précis, introuvables, combinaison avec les fichiers identiques) ; liens filtrés ; semaines ISO (dont changement d'année) ; PDF paginé (nombre de pages = objets `/Page`) ; fenêtre de galerie (menu *Afficher*, rafraîchissement, collection supprimée, *Tout copier*) |
| Analyse statique | `flake8` n'est pas installé sur le poste : contrôle des imports inutilisés des fichiers modifiés par un script `ast` (aucun) et compilation de tous les modules. `flake8 --select=F` reste exécuté en CI. |
| Métadonnées | `desktop-file-validate` : valide (simple remarque sur deux catégories principales) ; `appstreamcli validate` : réussi |

### 10. Build Debian

`./packaging/build_deb.sh` produit `dist/telegram-archive-explorer_1.6.0_all.deb`
(≈ 214 Ko, 69 modules Python). Contrôles :

- Version 1.6.0, *Depends* inchangés ;
- aucun test, environnement virtuel, cache ni capture dans le paquet ;
- `.desktop` installé sous le même nom qu'avant
  (`telegram-archive-explorer.desktop`), désormais issu du fichier commun,
  avec `Icon=telegram-archive-explorer` ;
- arborescence extraite : imports de la galerie et de l'export corrects,
  aucune dépendance obligatoire manquante avec le Python système ;
- lancement réel de l'application (`python3 main.py --db …`, Python système,
  dossier personnel isolé, bibliothèque fictive) : démarrage sans aucune
  erreur sur la sortie standard ni la sortie d'erreur pendant 10 s.

### 11. CI

Le workflow est inchangé sur le fond. Il passe aux actions `checkout` v5 et
`upload-artifact` v6, et surtout il exécute les 57 tests qui étaient ignorés.

| Exécution | Résultat |
|---|---|
| Run 46260907505 (commit `768f35b`) | **Échec** : 200 réussis, 1 en échec. Le nouveau test de la fixture appelait `git check-ignore`, que git refuse dans le conteneur (dépôt cloné par un autre utilisateur : « dubious ownership », code 128). Défaut du test, pas de l'application. GitHub signalait aussi Node.js 20 pour `upload-artifact@v5`. |
| Run 46261497514 (commit de correction) | **Réussi** en 6 min 15 s : flake8, compilation, **pytest 201 réussis, 0 ignoré** (contre 106 réussis et 56 ignorés en 1.3), `.deb` construit, vérifié et installé, aucune dépendance obligatoire manquante, plus aucun avertissement Node.js 20. Artefacts `paquet-debian` (≈ 217 Ko) et `resultats-tests` conservés. |

Correction : le test passe `-c safe.directory=<dépôt>` à git et affiche
l'erreur de git en cas d'échec.

### 12. Validations fonctionnelles

| Scénario | Exécuté par | Statut |
|---|---|---|
| Galerie filtrée par collection, favoris, fichiers introuvables, nom | `test_gallery_window_filters` ; capture `docs/screenshots/galerie_filtres.png` (bibliothèque fictive) | Validé (hors écran) |
| Semaine précédente / suivante | `test_neighbour_week` | Validé (logique) ; raccourcis non essayés sur un vrai bureau |
| PDF paginé | `test_pdf_pagination_and_footer` ; page 2 d'un PDF de 17 pages rendue en image et vérifiée visuellement | Validé |
| Non-régression : import, affichage, médias, recherche, statistiques, exports | Suite complète, dont les 56 tests désormais exécutables partout | Voir § 9 |
| Recherche sémantique, IA, OCR, transcription réels | — | Non validé (moteurs simulés uniquement, voir § 5) |
| Impression papier | — | Non validé |

### 13. Limitations restantes

- IA locale, OCR et transcription toujours validés avec des moteurs simulés
  seulement.
- AppImage et Flatpak jamais construits.
- Le filtre *Fichiers introuvables* repose sur le dernier contrôle
  (importation ou *Vérifier l'archive*), pas sur un contrôle en direct.
- Le PDF ne peut pas garder un long message entier sur une page.
- L'interface n'est testée que hors écran.

### 14. Recommandations pour la prochaine version

1. Exiger le succès de la CI (désormais complète) avant toute fusion, via une
   règle de protection de la branche `main`.
2. Sur la machine de test puissante : valider Ollama (embeddings et
   dialogue), Tesseract et whisper avec le protocole du complément 1.5.
3. Construire l'AppImage et le Flatpak sur une machine disposant des outils
   et du réseau, puis les essayer sur une installation propre.
4. Étendre la recherche par le sens aux textes des médias, une fois la
   recherche sémantique validée.


## Complément Windows (branche `windows-build`, en vue de la 1.7)

Demande : proposer aussi une version Windows. L'audit du code a montré une
base largement portable : Qt, `pathlib`, SQLite avec FTS5, ouverture des
fichiers par Qt, processus d'import démarrés en mode « spawn ». Seuls
quelques points étaient propres à Linux.

### Adaptations

| Point | Avant | Après |
|---|---|---|
| Bibliothèque | `~/.local/share/…` | `%LOCALAPPDATA%\telegram-archive-explorer\` sous Windows (`user_data_dir`) ; Linux inchangé |
| Réglages | `QSettings` natif, c'est-à-dire le **registre** sous Windows, impossible à sauvegarder comme un fichier | Fichier INI dans `%APPDATA%` sous Windows ; Linux inchangé |
| Protection par mot de passe | `os.getuid` (absent sous Windows : plantage), `/dev/shm` | Copie de travail dans `%LOCALAPPDATA%\…\travail`, sur le disque, privée par les droits du profil. L'interface l'indique en gras. Linux inchangé (mémoire vive) |
| Exécutable | — | `multiprocessing.freeze_support()` : sans cela, chaque processus d'import rouvrirait l'interface |
| Composants | Commandes `apt` / `dnf` | Commandes `winget` (Tesseract, FFmpeg), greffon SVG de Qt reconnu sous Windows (`qsvg.dll`) |
| Chemins de médias | Refus des chemins absolus selon le système courant | Lecteurs (`C:`), chemins réseau (`\\serveur`, `//serveur`) et racines refusés sur **tous** les systèmes, avant toute résolution : sous Windows, résoudre un chemin réseau contacterait le serveur |
| Fichiers produits | Fins de ligne du système | LF partout (exports, sauvegardes, dossier de preuve, rapport de diagnostic) |

Deux de ces défauts n'ont été révélés que par la première exécution des tests
sous Windows : CRLF dans `empreintes.sha256`, que `sha256sum` refusait, et
`\` dans les chemins du diagnostic. Ils sont corrigés.

### Tests

- Les tests de droits POSIX (0600, 0700) sont vérifiés sous Linux. Sous
  Windows, ces droits n'existent pas : l'aide `assert_private` vérifie
  seulement l'existence du fichier, sans neutraliser le contrôle sous Linux.
- Faux exécutables (tesseract, ffmpeg, whisper-cli) : lanceur `.cmd` sous
  Windows.
- Nouveau `tests/test_windows.py` (16 tests). Il vérifie, sur tous les
  systèmes, les chemins Windows refusés, les dossiers de données et du coffre,
  les commandes `winget`, la détection de l'application empaquetée, la
  présence de `freeze_support` et des réglages en fichier. Un test réel est
  propre à Windows.

### Construction

- `packaging/windows/` : `telegramor.spec` (PyInstaller, dossier autonome,
  sans console, sans UPX), `make_icon.py` (icône `.ico` produite par Qt à
  partir du SVG), `build_windows.ps1`, `requirements-windows.txt`,
  `LISEZMOI-WINDOWS.txt`.
- CI : nouveau job `windows-latest` (Python 3.13, dépendances PyPI). Il
  exécute pytest, construit l'application, puis l'essaie : import d'un
  export fictif par l'exécutable, avec 2 processus d'analyse forcés, et
  démarrage de l'interface hors écran pendant 15 s, en vérifiant qu'un seul
  processus tourne. Le zip et son empreinte sont conservés comme artefact.

### Résultats

| Exécution | Résultat |
|---|---|
| Run 47508887634 | Linux réussi. Windows : 215 réussis, 2 en échec (CRLF, `\` : défauts réels, corrigés) |
| Run 47509524449 | **Les deux jobs réussis.** Linux : 216 réussis, 1 ignoré (le test propre à Windows). Windows : **217 réussis**. Construction : `Telegramor-1.6.0-windows-x64.zip` (70,6 Mo, 301 fichiers, 175 Mo décompressés). Import par l'exécutable : 40 blocs, 32 messages, 0 erreur. Interface : démarrée, un seul processus. |

Contenu vérifié : exécutable, LISEZMOI, greffons Qt SVG, ICO et multimédia,
traduction française, lxml, cryptography. Ni tests ni numpy. Empreinte
SHA-256 vérifiée après téléchargement.

### Non validé

- L'affichage et l'usage réels sur un bureau Windows (CI hors écran
  uniquement), dont SmartScreen et le lecteur vidéo.
- OCR, transcription et IA avec de vrais moteurs sous Windows.
- Aucun installateur (`setup.exe`) ni signature de code.

La release 1.7 sera publiée après un premier essai sur un vrai PC Windows.
