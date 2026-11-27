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
  - **Haiku 5.5 retenu** pour l'extraction en production : +2 points d'exactitude pour Sonnet, contre un coût ~14x supérieur (0,14 $ vs 1,97 $ pour 1000 fiches). Le gain ne justifie pas le surcoût.
  - Analyse d'erreurs sur le jeu dev (10 erreurs en v1) : 8 étaient en fait des erreurs du **gold set** (remplissage mécanique non vu par Julien, ex. tag "autre risque" alors que le motif nomme une substance chimique précise), pas du LLM — corrigées dans `evals/gold_extraction.csv`. Seules 2 révélaient de vrais trous du prompt (corrigés en v2/v3).
  - Pas de nouvelle itération du prompt sur les erreurs du jeu test (14 erreurs pour Haiku) : ça contaminerait l'évaluation finale. Documenté comme limite connue plutôt que corrigé immédiatement.
- **Chiffre clé :** dev 90,1→96,0→97,0 % sur 3 versions de prompt. Test : Haiku 85,9 %, Sonnet 87,9 %, coût Sonnet ≈ 14x celui de Haiku.
- **Limite connue (pour le README, section limites) :** sur le jeu test, 6 des 14 erreurs de Haiku concernent `defaut_securite` mal classé (confondu avec `non_conformite_etiquetage`, `allergene_non_declare`, `corps_etranger`...) — c'est la catégorie la plus hétérogène de la taxonomie (tout risque physique sans substance nommée), donc la plus dure à cerner pour le modèle.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - À corriger : premier lancement sur 100 fiches a planté à la 61e (JSON tronqué, `max_tokens` trop bas) sans gestion d'erreur — corrigé (budget plus large, reprise sur erreur, écriture au fil de l'eau).
  - À corriger : première comparaison Haiku/Sonnet sur les allergènes donnait P=R=33 % à cause d'un bug de normalisation du script de comparaison (accents, `_` vs espace, `œ` non décomposé par `unicodedata`) — les 3 prédictions étaient en réalité toutes correctes une fois le texte normalisé correctement.
  - Bien fait : a reconnu que les gains de prompt v2→v3 sur le jeu dev touchaient des cas limites avec rendement décroissant, et a proposé d'arrêter l'itération plutôt que de sur-ajuster.
