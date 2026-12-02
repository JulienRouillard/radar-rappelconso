import duckdb

CSV_PATH = "ingestion/data/rappelconso-v2.csv"

with open(CSV_PATH, "rb") as f:
    raw = f.read()
cleaned = raw.replace(b"\xef\xbb\xbf", b"")
if cleaned != raw:
    with open(CSV_PATH, "wb") as f:
        f.write(cleaned)

con = duckdb.connect("rappelconso.duckdb")
con.execute("CREATE SCHEMA IF NOT EXISTS raw")
con.execute("""
    CREATE OR REPLACE TABLE raw.rappels AS
    SELECT * FROM read_csv(
        'ingestion/data/rappelconso-v2.csv',
        delim=';', header=true, quote='"', all_varchar=true
    )
""")
con.execute("ALTER TABLE raw.rappels ADD PRIMARY KEY (numero_fiche)")

count = con.execute("SELECT count(*) FROM raw.rappels").fetchone()[0]
print(f"raw.rappels : {count} lignes")
