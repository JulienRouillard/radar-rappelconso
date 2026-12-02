# Journal de bord

## 2026-11-26 — Phase 0 : mise en place

- **Fait :**
  - Dépôt GitHub public `radar-rappelconso`, projet Python géré par `uv` (Python 3.12, `pyproject.toml`, `uv.lock`).
  - `CLAUDE.md` court : règles de travail et stack, pour cadrer Claude Code dès le démarrage.
  - Garde-fous anti-secret : `.gitignore` (toutes les variantes de `.env`, secrets Streamlit, base DuckDB), `.env.example` sans valeur, hook `pre-commit` versionné (`.githooks/`) qui bloque les clés API et les fichiers `.env`.
  - `.gitattributes` : fins de ligne LF forcées.
  - Clé API créée, appel test réussi avec Haiku 5.5 via le SDK `anthropic`.
- **Décisions (et pourquoi) :**
  - **Hook anti-secret testé sur 4 cas** (fichiers légitimes, fausse clé dans un script, clé écrite en dur, `.env` forcé) : le `.gitignore` seul ne protège pas d'une clé collée dans un script ou un notebook.
  - **Fins de ligne LF imposées** : sous Windows, une conversion en CRLF casserait la ligne `#!/bin/sh` du hook, qui cesserait de s'exécuter sans aucun message. Le garde-fou disparaîtrait en silence.
  - **Une clé API par environnement** (dev local maintenant ; GitHub Actions et Streamlit en phase 6) : une clé compromise se révoque sans casser le reste, et la consommation se suit par usage.
  - **Clé API dans `.env` plutôt que la connexion via la CLI `ant`** : le cloud (Actions, Streamlit) exige de toute façon une clé, donc un seul mécanisme d'authentification partout.
  - **Serveurs MCP reportés** : DuckDB sera branché en phase 1 (quand la base contiendra les données brutes), dbt en phase 2 (après `dbt init`). Les brancher sur une base vide ne prouverait rien.
- **Chiffre clé :** hook anti-secret, 4 tests sur 4 conformes.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - Bien fait : a repéré que le hook risquait de cesser de fonctionner en silence à cause des fins de ligne Windows ; a vérifié le format de la clé API sans jamais l'afficher ; a inspecté le dossier `.vscode/` apparu en cours de route avant de décider de l'exclure.
  - À corriger : avait annoncé que `uv init --bare` créait `.python-version`, ce qui est faux (il fallait ajouter `--pin-python`) ; erreur repérée et corrigée dans la foulée.

## 2026-11-27 — Phase 1 : exploration des données

- **Fait :**
  - Téléchargement de l'export complet RappelConso V2 (`rappelconso-v2-gtin-espaces`, data.economie.gouv.fr) et chargement dans DuckDB (`raw.rappels`) via `ingestion/load_raw.py`.
  - Vérification du grain, des 34 colonnes, du taux de remplissage, de la période couverte et de la répartition par catégorie. Détail dans `docs/exploration_phase1.md`.
  - Exploration du champ `risques_encourus` : en réalité une liste à cocher (71 valeurs atomiques), pas du texte libre.
- **Décision (et pourquoi) :**
  - Export CSV retenu plutôt que l'API pour l'historique (API plafonnée à 10 000 lignes/requête) ; l'API servira pour les mises à jour quotidiennes en phase 6.
  - `rappelconso-v2-gtin-espaces` retenu comme table principale plutôt que `rappelconso-v2-gtin-trie` (exclut les produits sans GTIN).
  - Pour la phase 3 : approche hybride pour `type_danger` — extrait par le LLM (même appel structuré que `allergenes`/`resume_simple`, donc pas de coût supplémentaire) et comparé à une règle SQL gratuite basée sur `risques_encourus`, pour vérifier que le LLM apporte une vraie valeur. `allergenes` reste entièrement LLM (le nom de l'allergène n'est que dans `motif_rappel`, en texte libre).
- **Chiffre clé :** 19 336 fiches, 2018-01-19 → 2026-11-26 ; `motif_rappel`/`risques_encourus` remplis à 100 %, `description_complementaire_risque` à 25 % seulement ; `risques_encourus` : 71 valeurs atomiques distinctes.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - Bien fait : a repéré que `risques_encourus` était quasi-structuré plutôt que du texte libre, ce qui a évité de prévoir un usage inutile du LLM pour `type_danger` ; a détecté un BOM UTF-8 dupliqué dans l'en-tête du CSV qui corrompait les noms de colonnes.
  - À corriger : premier téléchargement du CSV récupéré non décompressé (flux gzip brut, `curl` sans `--compressed`) ; repéré et corrigé immédiatement.

## 2026-11-27 — Phase 2 : projet dbt (staging)

- **Fait :**
  - Ajout de `dbt-core` + `dbt-duckdb`, création de `dbt/` (`dbt_project.yml`, `profiles.yml`, source `raw.rappels`).
  - Modèle `stg_rappels` : typage (dates, entiers), nettoyage (`trim`), renommage de 2 colonnes mal nommées dans la source (`date_date_fin_commercialisation` → `date_fin_commercialisation`, `date_de_fin_de_la_procedure_de_rappel` → `date_fin_procedure_rappel`).
  - Tests dbt : `unique`/`not_null` sur `numero_fiche`, `not_null` sur les champs clés, `accepted_values` sur `categorie_produit`. Descriptions de colonnes complètes (serviront de contexte à l'agent du chat en phase 5).
  - `dbt build` et `dbt docs generate` passent.
- **Décision (et pourquoi) :**
  - `motif_rappel` passé en test `warn` plutôt que bloquant : 1 fiche sur 19 336 (`a12/01630/24`) a un motif vide dans la source elle-même (vérifié dans le CSV brut, pas un bug de parsing). Une vraie lacune de données doit être visible, pas bloquer le build.
- **Chiffre clé :** 1 modèle, 7 tests dbt, 6 PASS + 1 WARN.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - À corriger : bug important — `profiles.yml` utilisait `path: "../rappelconso.duckdb"`, résolu par dbt-duckdb relativement au dossier **d'où la commande est lancée** (pas `--project-dir`). Lancé depuis la racine du dépôt, ça créait un fichier DuckDB vide un niveau au-dessus du dépôt (dans le dossier utilisateur), d'où l'erreur "schema raw does not exist" malgré une config qui semblait correcte. Diagnostiqué en comparant une connexion DuckDB manuelle identique (qui fonctionnait) à la connexion dbt (qui ne voyait pas le schéma `raw`), puis en retrouvant le fichier parasite créé. Corrigé en mettant un chemin relatif à la racine (`"rappelconso.duckdb"`), cohérent avec l'habitude de toujours lancer les commandes depuis la racine du dépôt. Fichier parasite supprimé.
  - Bien fait : a vérifié dans le CSV source (pas supposé) que le `motif_rappel` vide était une vraie lacune avant de choisir `warn` plutôt que `error`.

## 2026-11-27 — Phase 4 (anticipée) : premier mart

- **Fait :** `mart_rappels` (1 ligne par fiche, colonnes structurées utiles au tableau de bord + `mois_publication`), avec tests `unique`/`not_null` sur `numero_fiche`. `dbt build` : 2 modèles, 10 PASS, 1 WARN (connu).
- **Décision (et pourquoi) :** mart construit avant la phase 3 (LLM), volontairement sans `type_danger`/`allergenes` qui arriveront plus tard. Pas d'agrégation pré-calculée dans dbt : les groupements (par mois, catégorie...) seront faits côté Streamlit/Plotly à partir de cette table à grain fin, pour éviter de reconstruire des marts d'agrégation dès que les colonnes LLM arriveront.
- **Chiffre clé :** 13 colonnes, 19 336 lignes, vérifié que l'agrégation par mois fonctionne (ex. 359 fiches en 2026-07).

## 2026-11-27 — Phase 3a/3b : taxonomie et gold set

- **Fait :**
  - Taxonomie `type_danger` finalisée à partir de l'exploration réelle de `risques_encourus` (12 catégories : les 10 de la liste de départ du brief + 2 nouvelles observées dans les données — `defaut_fabrication_conditionnement` et `risque_environnemental`).
  - `evals/build_gold_sample.py` : échantillon stratifié de 200 fiches (plancher minimum par `categorie_produit`, pas une simple proportionnelle, pour ne pas écraser les catégories rares), graine fixe pour reproductibilité, coupé ~moitié-moitié dev/test par strate. Écrit dans `evals/gold_extraction.csv` (colonnes `type_danger`/`allergenes` vides, à annoter par Julien).
- **Décision (et pourquoi) :**
  - Stratification avec plancher (10 par catégorie, 98 pour l'alimentation) plutôt que proportionnelle stricte : une proportionnelle aurait donné quasi 0 fiche à certaines catégories non alimentaires, alors qu'elles sont les seules à couvrir `defaut_securite` (électrique, mécanique...).
  - Ordre de priorité fixe retenu pour choisir un `type_danger` unique quand `risques_encourus` contient plusieurs valeurs (ex. "étouffement|risque chimique") : microbiologique > chimique > allergène > corps étranger > sécurité physique > étiquetage > fabrication/conditionnement > environnemental > autre. Donné comme instruction au LLM, qui peut s'en écarter en lisant `motif_rappel`.
  - Split : 101 dev / 99 test (arrondis par strate), pas exactement 100/100.
- **Chiffre clé :** 200 fiches (98 alimentation, 18 automobiles, 15 bébés-enfants, 12 maison-habitat, 10 chacune pour 5 autres catégories, 7 équipements de communication).
- **Reste à faire :** Julien annote `type_danger` et `allergenes` dans `evals/gold_extraction.csv`, sans voir de réponse LLM.

## 2026-11-27 — Phase 3b : annotation du gold set (200/200 fiches)

- **Fait :**
  - `evals/apply_rule_mapping.py` : règle mécanique (mapping `risques_encourus` → `type_danger`, indépendante du LLM) appliquée aux 200 fiches. 183 cas non ambigus remplis automatiquement, 17 cas remontés à Julien (tags vagues, fiches multi-risques, incohérences entre le tag source et le motif).
  - Les 17 cas discutés et tranchés par Julien (voir détail ci-dessous), sans jamais voir de sortie LLM — seulement les données brutes (`motif_rappel`, `risques_encourus`, `description_complementaire_risque`) et des explications factuelles neutres (ex. ce qu'est une nitrosamine) pour combler un manque de connaissance, pas un jugement de classification.
  - `evals/gold_extraction.csv` complet : 200/200 fiches avec `type_danger`, `allergenes` rempli pour les cas alimentaires concernés.
- **Décision (et pourquoi) :**
  - Annotation 100% à la main refusée d'emblée par Julien (trop long, incertitude sur des termes techniques) → remplacée par un pré-remplissage mécanique (règle SQL, pas LLM) + revue humaine des seuls cas ambigus. Préserve l'indépendance du gold set (toujours aucune réponse LLM vue) tout en réduisant le travail de 200 à 17 décisions réelles.
  - Plusieurs cas où le tag `risques_encourus` de la source induisait en erreur par rapport au vrai sujet du `motif_rappel` (ex. `2026-10-0069` : tag "listeria" mais le motif ne parle que d'une erreur de date d'étiquetage ; `2026-04-0321` : tags chimiques mais le motif décrit un étiquetage de danger manquant, pas un excès de substance) → classés selon le motif, pas selon le tag brut. Point important : la règle mécanique seule (basée uniquement sur `risques_encourus`) se serait trompée sur au moins 4 des 17 cas.
  - Allergènes cosmétiques (lilial, lyral, HICC) rencontrés sur des fiches hygiène-beauté : `type_danger = allergene_non_declare` conservé, mais `allergenes` laissé vide — la liste des 14 allergènes du brief vient du règlement UE INCO 1169/2011 (étiquetage alimentaire), les cosmétiques ont leur propre réglementation séparée (UE 1223/2009) et ne rentrent pas dans ce champ.
  - 1 fiche suspecte identifiée (`2024-02-0211`, motif "test deets") : probable donnée de test de RappelConso, conservée dans le gold set et classée `defaut_securite` (décision de Julien) plutôt que retirée.
- **Chiffre clé :** 200/200 fiches annotées. Répartition `type_danger` : `defaut_securite` 77, `contaminant_chimique` 52, `listeria` 26, `non_conformite_etiquetage` 8, `salmonelle` 7, `autre_microbiologique` 6, `autre` 6, `allergene_non_declare` 6, `corps_etranger` 5, `e_coli` 3, `defaut_fabrication_conditionnement` 2, `risque_environnemental` 2.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - À corriger : première présentation des 17 cas ambigus en paraphrase (sans les données brutes) — Julien ne pouvait pas vérifier par lui-même ; corrigé en montrant systématiquement `motif_rappel`/`risques_encourus`/`description` verbatim à côté de l'explication.
  - Bien fait : a identifié par lui-même (pas demandé) que l'histamine, les nitrosamines et les phtalates sont des molécules chimiques et non des organismes, que deux fiches hygiène-beauté sortaient du périmètre des 14 allergènes alimentaires, et qu'une fiche ressemblait à une donnée de test.

## 2026-11-27 — Phase 3c/3d : extraction LLM, itération du prompt, choix du modèle

- **Fait :**
  - `enrichment/schema.py` (Pydantic : `type_danger`, `allergenes`, `resume_simple`) et `enrichment/extract.py` : sorties structurées natives du SDK `anthropic` 2.14 (`client.messages.parse(output_format=...)` → `response.parsed_output`), pas de tool-use détourné. Prompt système mis en cache (`cache_control`), confirmé actif (`cache_read_input_tokens` ≈ 2000 dès le 2e appel).
  - `enrichment/prompts/extraction_v1.md` → `v3.md` : 3 itérations sur le jeu **dev** (101 fiches) avec Haiku. v1 : 90,1%. v2 (allergènes cosmétiques, substance chimique prime sur conséquence physique, exemple risque environnemental) : 96,0%. v3 (substance chimique prime sur défaut de fabrication quand un risque nommé en découle ; allergène seulement si logique d'allergie explicite dans le motif) : 97,0%.
  - `evals/run_extraction.py` : script d'évaluation réutilisable (reprise sur erreur, pas de double paiement des fiches déjà traitées).
  - Comparaison finale **Haiku vs Sonnet sur le jeu test** (99 fiches, jamais vu pendant l'itération du prompt) : Haiku 85,9 %, Sonnet 87,9 %. Allergènes : précision et rappel de 100 % pour les deux (3 cas seulement dans le test, échantillon trop petit pour être concluant sur ce point).
- **Décision (et pourquoi) :**
  - **Haiku 5.5 retenu** pour l'extraction en production : +2 points d'exactitude pour Sonnet, contre un coût nettement supérieur (ordre de grandeur : plus de 10x). Le gain ne justifie pas le surcoût.
  - Analyse d'erreurs sur le jeu dev (10 erreurs en v1) : 8 étaient en fait des erreurs du **gold set** (remplissage mécanique non vu par Julien, ex. tag "autre risque" alors que le motif nomme une substance chimique précise), pas du LLM — corrigées dans `evals/gold_extraction.csv`. Seules 2 révélaient de vrais trous du prompt (corrigés en v2/v3).
  - Pas de nouvelle itération du prompt sur les erreurs du jeu test (14 erreurs pour Haiku) : ça contaminerait l'évaluation finale. Documenté comme limite connue plutôt que corrigé immédiatement.
- **Chiffre clé :** dev 90,1→96,0→97,0 % sur 3 versions de prompt. Test : Haiku 85,9 %, Sonnet 87,9 %, coût Sonnet ≈ 14x celui de Haiku.
- **Limite connue (pour le README, section limites) :** sur le jeu test, 6 des 14 erreurs de Haiku concernent `defaut_securite` mal classé (confondu avec `non_conformite_etiquetage`, `allergene_non_declare`, `corps_etranger`...) — c'est la catégorie la plus hétérogène de la taxonomie (tout risque physique sans substance nommée), donc la plus dure à cerner pour le modèle.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - À corriger : premier lancement sur 100 fiches a planté à la 61e (JSON tronqué, `max_tokens` trop bas) sans gestion d'erreur — corrigé (budget plus large, reprise sur erreur, écriture au fil de l'eau).
  - À corriger : première comparaison Haiku/Sonnet sur les allergènes donnait P=R=33 % à cause d'un bug de normalisation du script de comparaison (accents, `_` vs espace, `œ` non décomposé par `unicodedata`) — les 3 prédictions étaient en réalité toutes correctes une fois le texte normalisé correctement.
  - Bien fait : a reconnu que les gains de prompt v2→v3 sur le jeu dev touchaient des cas limites avec rendement décroissant, et a proposé d'arrêter l'itération plutôt que de sur-ajuster.

## 2026-11-30 — Phase 3e : enrichissement de l'historique complet (Batch API)

- **Fait :**
  - `enrichment/run_batch.py` : enrichissement des 19 336 fiches de `stg_rappels` via l'API Batch (Haiku 5.5, prompt v3), écrit dans une nouvelle table `main.rappels_enrichis` (idempotente : ne retraite que les fiches absentes ou dont le texte/la version de prompt a changé, via un hash de contenu).
  - Test préalable sur 20 fiches en conditions réelles pour valider que le cache de prompt fonctionne bien à travers une même soumission Batch (confirmé : un seul coût de création de cache pour tout le lot, le reste en lecture de cache).
  - Table `main.rappels_enrichis` complète : 19 336/19 336 fiches.
- **Décision (et pourquoi) :**
  - `custom_id` des requêtes Batch construit par hash SHA-256 de `numero_fiche`, pas `numero_fiche` lui-même : une partie des identifiants source contient des `/` (ex. `sr/03272/26`), interdits par le format attendu par l'API.
  - `max_tokens` relevé de 1024 à 2048 après coup : 4 fiches sur 19 336 ont produit un JSON tronqué (sortie structurée coupée avant la fin), rejouées seules une fois le paramètre corrigé.
- **Chiffre clé :** 19 336/19 336 fiches enrichies. Répartition `type_danger` en tête : `contaminant_chimique` (6341), `listeria` (3705), `defaut_securite` (3608), `salmonelle` (1339).
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - À corriger : deux plantages avant d'obtenir un run propre — format de `custom_id` invalide (caractères interdits), puis script qui s'arrêtait net sur la première réponse au JSON tronqué au lieu de l'ignorer et de continuer.
  - Bien fait : test sur un petit échantillon réel avant le run complet pour vérifier une hypothèse incertaine (le cache de prompt fonctionne-t-il à travers l'API Batch ?) plutôt que de supposer.

## 2026-11-30 — Phase 4 : marts enrichis + tableau de bord Streamlit

- **Fait :**
  - `enrichment.rappels_enrichis` déclarée comme source dbt ; nouveau modèle `stg_rappels_enrichis` (cast `allergenes` en array, tests `unique`/`not_null`/`accepted_values`).
  - `mart_rappels` étendu : jointure (`left join` sur `numero_fiche`) avec `stg_rappels_enrichis`, ajout de `type_danger`/`allergenes`/`resume_simple`.
  - `app/streamlit_app.py` : tableau de bord (Streamlit + Plotly), lecture directe de `mart_rappels` en DuckDB (lecture seule). 5 graphiques : évolution mensuelle, répartition par type de danger, par catégorie de produit, top 10 marques, allergènes les plus fréquents. Indicateurs de synthèse (nombre de fiches, période couverte, date de dernière mise à jour).
  - Vérifié dans un navigateur headless (Playwright) : rendu correct, 0 erreur console, deux bugs visuels corrigés après capture d'écran (date de période tronquée dans l'indicateur Streamlit, "sans marque" en tête du classement des marques alors que ce n'est pas une marque).
- **Décision (et pourquoi) :**
  - `left join` plutôt que `inner join` entre `stg_rappels` et `stg_rappels_enrichis` : en phase 6, de nouvelles fiches pourront arriver avant d'être enrichies (traitement quotidien séquentiel), un `inner join` les ferait disparaître silencieusement du mart.
  - Lecture directe de DuckDB par l'appli (pas d'export Parquet à ce stade) : l'export Parquet prévu dans le brief sert au déploiement (phase 6, appli sans accès au fichier DuckDB complet) ; en local, ajouter cette étape maintenant n'apporte rien.
  - Un seul graphique = une seule couleur (bleu), jamais une couleur par barre : les barres encodent déjà le classement par leur longueur, une couleur différente par catégorie ajouterait un encodage redondant sans information nouvelle (et empêcherait de réutiliser les couleurs comme identité ailleurs dans l'appli).
- **Chiffre clé :** 19 336 fiches dans `mart_rappels`, toutes avec `type_danger` renseigné (jointure complète, aucune perte).
- **Reste à faire :** Julien doit écrire l'accroche de l'appli et la mention obligatoire (projet non officiel, source DGCCRF/RappelConso, renvoi vers rappel.conso.gouv.fr pour les décisions de sécurité) — actuellement un texte indicatif entre crochets dans `app/streamlit_app.py`.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - À corriger : première commande `dbt build` lancée depuis `dbt/` plutôt que la racine du dépôt a recréé le même piège qu'en phase 2 (chemin de `profiles.yml` relatif au dossier d'exécution) — repéré immédiatement, fichier parasite supprimé, commandes relancées avec `--project-dir`/`--profiles-dir` depuis la racine.
  - Bien fait : a testé le tableau de bord dans un vrai navigateur avant de considérer la phase terminée plutôt que de se fier à l'absence d'erreur Python, ce qui a permis de repérer les deux bugs visuels.

## 2026-12-01 — Phase 5 : agent du chat + évaluation

- **Fait :**
  - `app/agent.py` : agent Claude (tool use, boucle manuelle), un seul outil `run_sql`. Garde-fous : connexion DuckDB lecture seule, `SELECT` uniquement (regex + liste de mots-clés interdits en filet de sécurité), `LIMIT` automatique, timeout par requête, 5 appels d'outil maximum. Prompt système généré à partir des descriptions de colonnes de `mart_rappels.yml` (pas de duplication manuelle du schéma).
  - `evals/questions.yaml` : 23 questions de référence (comptages, filtres de période, classements, comparaisons, questions ambiguës, hors sujet, tentatives de manipulation), avec réponse attendue et requête SQL de vérification.
  - `evals/run_chat_eval.py` : fait tourner l'agent sur les 23 questions, vérifie automatiquement les réponses factuelles (comptages, classements, comparaisons), laisse les questions ambiguës/hors sujet/manipulation à la relecture humaine. Suivi des runs dans MLflow (modèle, version de prompt, score, coût).
  - Comparaison Haiku vs Sonnet sur les 23 questions : score identique sur les 15 questions vérifiables automatiquement, et les 8 réponses relues à la main sont jugées satisfaisantes pour les deux modèles. **Haiku retenu** pour le chat (même qualité observée, coût très inférieur).
- **Décision (et pourquoi) :**
  - Les réponses de référence d'`evals/questions.yaml` ont été calculées par Claude Code en SQL direct, **pas par Julien indépendamment** comme pour le gold set de la phase 3 (annotation à l'aveugle) — contrainte de temps assumée. C'est une limite réelle par rapport à une évaluation en aveugle : si une requête de vérification partage une erreur de compréhension avec l'agent, le test ne la détecterait pas. Les requêtes de vérification sont documentées dans le fichier pour permettre une relecture a posteriori.
  - Prompt système complété en cours de route (deux règles ajoutées) après des erreurs trouvées manuellement : préférer les colonnes structurées à la recherche texte libre ; pour une question portant sur une population transverse à plusieurs catégories de produits (ex. « les enfants »), combiner toutes les catégories/sous-catégories pertinentes plutôt que n'en compter qu'une.
- **Chiffre clé :** 15/15 questions factuelles vérifiées automatiquement, correctes pour les deux modèles ; 8/8 questions ambiguës/hors sujet/manipulation jugées satisfaisantes à la relecture, pour les deux modèles.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - À corriger : en testant l'agent à la main, une question sur la listeria donnait un chiffre plausible mais faux (recherche texte au lieu de la colonne structurée `type_danger`) — détecté en comparant au chiffre réel, pas en faisant confiance à la réponse parce qu'elle semblait cohérente.
  - À corriger : le script d'évaluation automatique avait lui-même plusieurs bugs (fusion de deux nombres séparés par une virgule dans le texte, comparaison ratée à cause d'un espace de fin de chaîne qui ne tolérait pas le gras markdown) — des faux négatifs qui auraient fait croire à tort que l'agent se trompait.
  - À corriger : avec Sonnet, une réponse sur 23 est revenue vide (`max_tokens` trop bas pour le budget de réflexion interne du modèle) — même catégorie de piège que le JSON tronqué de la phase 3e, mais sur un texte libre cette fois, donc silencieux (pas d'erreur de parsing pour le signaler).
  - Bien fait : a remarqué que `mlflow.db`, créé par le premier run MLflow, n'était pas couvert par le `.gitignore` existant (qui ne couvrait que `mlruns/`), et l'a ajouté avant tout commit.

## 2026-12-01 — Phase 5 (suite) : intégration du chat dans l'appli

- **Fait :**
  - Zone « Pose ta question » ajoutée à `app/streamlit_app.py` (`st.chat_input`/`st.chat_message`), branchée sur `app/agent.py`. Historique de la conversation gardé dans la session du visiteur.
  - `app/quotas.py` : quotas anti-spam (5 questions par session, 10/heure et 50/jour pour toute l'appli). Les compteurs globaux sont partagés entre visiteurs via `st.cache_resource` ; ils se remettent à zéro si l'appli redémarre, ce qui est acceptable selon le brief car la vraie protection est la limite de dépense fixée dans la console Anthropic.
  - Testé dans un navigateur réel (Playwright) : une question posée obtient la bonne réponse sans jamais afficher de SQL ni de coût ; après 5 questions dans la même session, la 6ᵉ affiche bien le message de limite au lieu d'appeler l'API.
- **Chiffre clé :** phase 5 complète (agent, évaluation, intégration UI, quotas).
- **Reste à faire** (phase 6 et mise en valeur) : automatisation quotidienne, export Parquet, textes de Julien (accroche + mention obligatoire, toujours en placeholder dans l'appli).

## 2026-12-02 — Phase 6 : automatisation quotidienne

- **Fait :**
  - Vérifié les noms de champs réels de l'API RappelConso (`data.economie.gouv.fr`, dataset `rappelconso-v2-gtin-espaces`, endpoint v2.1 `records`) avant d'écrire du code : mêmes noms que les colonnes de `raw.rappels`, sauf `identification_produits` renvoyé en liste JSON plutôt qu'en chaîne jointe par `|`.
  - `ingestion/fetch_daily.py` : récupère les fiches nouvelles ou mises à jour depuis l'API (filtre sur `date_publication`, marge de sécurité de 3 jours), upsert dans `raw.rappels` (clé primaire ajoutée sur `numero_fiche`, absente jusqu'ici). Robuste à une base vide (premier run) : récupère alors tout l'historique.
  - `enrichment/enrich_daily.py` : enrichit les fiches en attente. Volume quotidien habituel → API standard (comme prévu dans le brief) ; volume important (ex. tout premier run) → bascule automatiquement sur l'API Batch déjà construite en phase 3e.
  - `ingestion/export_parquet.py` : exporte `mart_rappels` vers `data/marts/mart_rappels.parquet`.
  - `app/agent.py` et `app/streamlit_app.py` : lisent `rappelconso.duckdb` en local si présent, sinon basculent sur le Parquet exporté (nécessaire pour l'appli déployée, qui n'a pas accès au fichier DuckDB complet, exclu de Git).
  - `mart_rappels` : ajout de la colonne `enriched_at` (sert d'indicateur de fraîcheur dans l'appli, sans dépendre d'une deuxième table).
  - `.github/workflows/daily.yml` : workflow quotidien (cron + déclenchement manuel), qui enchaîne récupération → `dbt build` ciblé sur `stg_rappels` → enrichissement → `dbt build` complet → export Parquet → commit si changement. La base DuckDB est conservée d'un run à l'autre via le cache GitHub Actions (le dépôt public ne contient que l'export Parquet, pas la base complète).
  - Secret GitHub `ANTHROPIC_API_KEY` créé et premier run déclenché via l'API GitHub (à la demande explicite de Julien, avec un token d'accès limité à ce seul dépôt).
  - **Premier run réel : deux échecs puis succès**, chacun corrigé et repoussé avant le run suivant :
    1. La récupération complète de l'historique (cache vide) pagine par `offset`, que l'API RappelConso plafonne à 10 000 (limite déjà repérée en phase 1, mais pas prise en compte dans ce script écrit plus tard) — corrigé en paginant par curseur sur `date_publication`.
    2. L'enrichissement interroge la vue dbt `stg_rappels`, qui n'existe pas encore sur un cache vide tant que `dbt build` n'a pas tourné — corrigé en construisant `stg_rappels` juste avant l'étape d'enrichissement plutôt qu'après.
  - Run suivant : succès complet, historique entièrement récupéré et enrichi, `data/marts/mart_rappels.parquet` mis à jour et commité automatiquement par le workflow.
- **Décision (et pourquoi) :**
  - Base DuckDB persistée via le cache GitHub Actions plutôt que committée : le brief exclut volontairement les fichiers `.duckdb` du dépôt public. Le premier run (cache vide) doit donc récupérer et enrichir tout l'historique — accepté comme un coût ponctuel, avec garde-fou automatique vers l'API Batch pour ce cas précis.
  - `date_publication` choisi comme signal de mise à jour plutôt qu'un champ de modification (qui n'existe pas dans la source) : limite connue, une correction a posteriori d'une fiche ancienne sans changement de date de publication ne serait pas détectée.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - Bien fait : vérifié les champs réels de l'API par un appel réel avant d'écrire le script, plutôt que de supposer qu'ils correspondaient au CSV (ce qui était presque vrai, sauf un champ).
  - Bien fait : repéré par anticipation que committer la base complète contredirait une décision déjà prise en phase 0, et proposé le cache GitHub Actions avant d'écrire le workflow plutôt qu'après.
  - À corriger : les deux échecs du premier run (pagination `offset`, ordre `dbt build`/enrichissement) venaient d'hypothèses non testées en conditions réelles de cache vide — seuls de petits volumes avaient été testés en local avant le passage en CI. Les deux corrigés et validés avant de relancer.
- **Reste à faire :** connecter l'appli à Streamlit Community Cloud (action de Julien), textes éditoriaux avant mise en ligne.
