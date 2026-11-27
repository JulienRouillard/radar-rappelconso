import csv

import duckdb

QUOTAS = {
    "alimentation": 98,
    "automobiles et moyens de déplacement": 18,
    "bébés-enfants (hors alimentaire)": 15,
    "maison-habitat": 12,
    "appareils électriques, outils": 10,
    "hygiène-beauté": 10,
    "vêtements, mode, epi": 10,
    "autres": 10,
    "sports-loisirs": 10,
    "equipements de communication": 7,
}

con = duckdb.connect("rappelconso.duckdb", read_only=True)
con.execute("SELECT setseed(0.42)")

quotas_values = ", ".join(f"('{cat}', {n})" for cat, n in QUOTAS.items())

rows = con.execute(f"""
    WITH quotas(categorie_produit, quota) AS (VALUES {quotas_values}),
    seeded AS (
        SELECT s.*, random() AS rnd
        FROM main.stg_rappels s
        WHERE s.motif_rappel IS NOT NULL
    ),
    ranked AS (
        SELECT *, row_number() OVER (PARTITION BY categorie_produit ORDER BY rnd) AS rn
        FROM seeded
    )
    SELECT
        r.numero_fiche,
        CASE WHEN r.rn <= ceil(q.quota / 2.0) THEN 'dev' ELSE 'test' END AS split,
        r.categorie_produit,
        r.sous_categorie_produit,
        r.date_publication,
        r.motif_rappel,
        r.risques_encourus,
        r.description_complementaire_risque,
        r.lien_vers_la_fiche_rappel,
        '' AS type_danger,
        '' AS allergenes
    FROM ranked r
    JOIN quotas q USING (categorie_produit)
    WHERE r.rn <= q.quota
    ORDER BY categorie_produit, split, numero_fiche
""").fetchall()

columns = [d[0] for d in con.description]

with open("evals/gold_extraction.csv", "w", newline="", encoding="utf-8-sig") as f:
    writer = csv.writer(f, delimiter=";")
    writer.writerow(columns)
    writer.writerows(rows)

print(f"{len(rows)} fiches écrites dans evals/gold_extraction.csv")
print("Par split :", con.execute(f"""
    WITH quotas(categorie_produit, quota) AS (VALUES {quotas_values}),
    seeded AS (
        SELECT s.*, random() AS rnd
        FROM main.stg_rappels s WHERE s.motif_rappel IS NOT NULL
    ),
    ranked AS (
        SELECT *, row_number() OVER (PARTITION BY categorie_produit ORDER BY rnd) AS rn
        FROM seeded
    )
    SELECT CASE WHEN r.rn <= ceil(q.quota / 2.0) THEN 'dev' ELSE 'test' END AS split, count(*)
    FROM ranked r JOIN quotas q USING (categorie_produit)
    WHERE r.rn <= q.quota
    GROUP BY 1
""").fetchall())
