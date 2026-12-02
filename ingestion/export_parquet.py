from pathlib import Path

import duckdb

DB_PATH = Path(__file__).parent.parent / "rappelconso.duckdb"
OUT_DIR = Path(__file__).parent.parent / "data" / "marts"

if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)
    out_path = OUT_DIR / "mart_rappels.parquet"
    con.execute(f"copy mart_rappels to '{out_path}' (format parquet)")
    n = con.execute("select count(*) from mart_rappels").fetchone()[0]
    print(f"{n} lignes exportées vers {out_path}")
