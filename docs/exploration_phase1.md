# Phase 1 — Exploration des données RappelConso V2

## Source et chargement

- Jeu retenu : `rappelconso-v2-gtin-espaces` (data.economie.gouv.fr) — correspond au dataset data.gouv.fr
  « RappelConso V2 - Rappels de produits ». La variante `rappelconso-v2-gtin-trie` est écartée comme table
  principale : elle exclut les produits sans code-barres (GTIN).
- Export CSV téléchargé (historique complet), chargé dans DuckDB via `ingestion/load_raw.py` → `raw.rappels`.
- L'API (limitée à 10 000 lignes/requête) sera utilisée en phase 6 pour les mises à jour quotidiennes
  (filtrage par date de publication), pas pour l'historique.

## Chiffres clés

- **19 336 fiches**, période couverte : 2018-01-19 → 2026-11-26.
- Grain : **`numero_fiche` est une clé unique** (aucune ligne dupliquée par version).
- 34 colonnes. Taux de remplissage (sélection) :

| Colonne | Remplissage |
|---|---|
| `motif_rappel`, `risques_encourus` | ~100 % (1 fiche sur 19 336 a `motif_rappel` vide : lacune réelle de la source) |
| `preconisations_sanitaires` | 37 % |
| `description_complementaire_risque` | 25 % |

- Répartition par `categorie_produit` : alimentation 73,2 %, automobiles 10,0 %, bébés-enfants 6,2 %, reste < 3 % chacun.

## Le champ `risques_encourus`

Contrairement à une première hypothèse, ce champ n'est **pas du texte libre** : c'est une liste à cocher,
valeurs combinées par `|` (ex. `"blessures|incendie"`). Sur 19 336 fiches : 334 combinaisons distinctes,
mais seulement **71 valeurs atomiques**.

Regroupées par familles observées (poids approximatif, en occurrences atomiques) :

| Famille | Poids | Exemples de valeurs brutes |
|---|---|---|
| Listeria | 3666 | listeria monocytogenes |
| Blessures / accidents physiques | ~3500 | blessures, étouffement, choc électrique, incendie, brûlures, noyade |
| Contaminants chimiques / pesticides | ~5000 | contaminants chimiques, pesticides, additifs, métaux lourds |
| Salmonelle | 1329 | salmonella spp |
| Allergène non déclaré | 666 | substances allergisantes non déclarées |
| Corps étranger | ~725 | inertes (verre, métal...), non inertes (insectes...) |
| E. coli | ~600 | escherichia coli (STEC ou non) |
| Anomalie d'étiquetage | 533 | anomalie d'étiquetage |
| Défaut de fabrication / conditionnement | ~546 | micro-fuites, thermoscellage défectueux |
| Autres microbes | ~600 | norovirus, clostridium, staphylocoque... |
| Risque environnemental | ~170 | "environnement", "risque environnemental" |
| Autre / non classé | ~800 | "autre risque" |

Les deux familles en gras-équivalent (défaut de fabrication, risque environnemental) ne figurent pas dans la
liste de départ du brief (§3a) — à garder en tête pour ajuster la taxonomie `type_danger` en phase 3, le reste
de la liste du brief est cohérent avec les données observées.

Pour `allergenes` (lequel des 14 allergènes réglementaires), `risques_encourus` ne suffit pas : il indique
seulement la présence d'un allergène non déclaré, jamais lequel. Le nom de l'allergène (sésame, soja, lait,
sulfites...) n'apparaît qu'en texte libre dans `motif_rappel`. Confirmé sur échantillon.

## Décision pour la phase 3

Approche hybride pour `type_danger` :
- Le LLM continue de l'extraire, dans le même appel structuré qui sort aussi `allergenes` et `resume_simple`
  (donc pas d'appel API supplémentaire, juste un champ de plus dans le JSON de sortie).
- Une règle SQL de référence (mapping `risques_encourus` → catégorie) sera calculée en parallèle, gratuite,
  pour comparer les deux lors de l'évaluation (phase 3d) et vérifier que le LLM apporte une valeur réelle.
- `allergenes` reste entièrement porté par le LLM (lecture de `motif_rappel`).

## Reste à faire (optionnel, phase 1)

Lecture manuelle de 20-30 fiches par Julien, pour affiner l'intuition avant l'annotation du gold set
(phase 3b) — non bloquant pour la suite.
