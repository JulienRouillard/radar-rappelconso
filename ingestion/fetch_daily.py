import time
from datetime import datetime, timedelta
from pathlib import Path

import duckdb
import requests

DB_PATH = Path(__file__).parent.parent / "rappelconso.duckdb"
DATASET = "rappelconso-v2-gtin-espaces"
API_URL = f"https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/{DATASET}/records"
PAGE_SIZE = 100
SAFETY_MARGIN_DAYS = 3
# Pas d'historique local (premier run, cache GitHub Actions vide) : tout récupérer depuis cette date.
EPOCH = "2000-01-01T00:00:00+00:00"

COLUMNS = [
    "date_publication", "numero_fiche", "numero_version", "nature_juridique_rappel",
    "categorie_produit", "sous_categorie_produit", "marque_produit", "modeles_ou_references",
    "identification_produits", "conditionnements", "date_debut_commercialisation",
    "date_date_fin_commercialisation", "temperature_conservation", "marque_salubrite",
    "informations_complementaires", "zone_geographique_de_vente", "distributeurs",
    "motif_rappel", "risques_encourus", "preconisations_sanitaires",
    "description_complementaire_risque", "conduites_a_tenir_par_le_consommateur",
    "numero_contact", "modalites_de_compensation", "date_de_fin_de_la_procedure_de_rappel",
    "informations_complementaires_publiques", "liens_vers_les_images",
    "lien_vers_la_liste_des_produits", "lien_vers_la_liste_des_distributeurs",
    "lien_vers_affichette_pdf", "lien_vers_la_fiche_rappel", "rappel_guid", "libelle", "id",
]


def fetch_new_records(cutoff_iso: str) -> list[dict]:
    # Pagine par date_publication (curseur) plutôt que par offset : l'API Opendatasoft
    # refuse les offsets au-delà de 10000, atteints lors d'une récupération complète.
    records = []
    seen_ids: set[str] = set()
    while True:
        resp = requests.get(API_URL, params={
            "where": f"date_publication >= date'{cutoff_iso}'",
            "order_by": "date_publication asc",
            "limit": PAGE_SIZE,
        })
        resp.raise_for_status()
        results = resp.json()["results"]
        new_results = [r for r in results if r["numero_fiche"] not in seen_ids]
        if not new_results:
            break
        records.extend(new_results)
        seen_ids.update(r["numero_fiche"] for r in new_results)
        cutoff_iso = results[-1]["date_publication"]
        if len(results) < PAGE_SIZE:
            break
        time.sleep(0.2)
    return records


def ensure_table(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("create schema if not exists raw")
    cols_sql = ",\n            ".join(f"{c} varchar" for c in COLUMNS)
    con.execute(f"""
        create table if not exists raw.rappels (
            {cols_sql},
            primary key (numero_fiche)
        )
    """)


def normalize(record: dict) -> dict:
    row = {}
    for col in COLUMNS:
        v = record.get(col)
        if isinstance(v, list):
            v = "|".join(v)
        row[col] = None if v is None else str(v)
    return row


def upsert(con: duckdb.DuckDBPyConnection, rows: list[dict]) -> None:
    cols_sql = ", ".join(COLUMNS)
    placeholders = ", ".join("?" for _ in COLUMNS)
    update_sql = ", ".join(f"{c} = excluded.{c}" for c in COLUMNS if c != "numero_fiche")
    for row in rows:
        con.execute(
            f"insert into raw.rappels ({cols_sql}) values ({placeholders}) "
            f"on conflict (numero_fiche) do update set {update_sql}",
            [row[c] for c in COLUMNS],
        )


if __name__ == "__main__":
    con = duckdb.connect(str(DB_PATH))
    ensure_table(con)
    cutoff = con.execute("select max(date_publication) from raw.rappels").fetchone()[0]

    if cutoff is None:
        print("Aucun historique local (premier run) : récupération complète depuis l'API.")
        cutoff_dt = datetime.fromisoformat(EPOCH)
    else:
        cutoff_dt = datetime.fromisoformat(cutoff) - timedelta(days=SAFETY_MARGIN_DAYS)
        print(f"Dernière fiche connue : {cutoff} (marge de sécurité : {SAFETY_MARGIN_DAYS} jours)")

    records = fetch_new_records(cutoff_dt.isoformat())
    print(f"{len(records)} fiches nouvelles ou mises à jour depuis {cutoff_dt.isoformat()}")

    if records:
        upsert(con, [normalize(r) for r in records])
        total = con.execute("select count(*) from raw.rappels").fetchone()[0]
        print(f"raw.rappels : {total} lignes au total")
