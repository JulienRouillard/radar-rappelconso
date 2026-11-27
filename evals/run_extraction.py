import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from enrichment.extract import extract_one, MODEL_HAIKU, PROMPT_VERSION

SPLIT = sys.argv[1] if len(sys.argv) > 1 else "dev"
MODEL = sys.argv[2] if len(sys.argv) > 2 else MODEL_HAIKU

with open("evals/gold_extraction.csv", encoding="utf-8-sig") as f:
    rows = [r for r in csv.DictReader(f, delimiter=";") if r["split"] == SPLIT]

fieldnames = [
    "numero_fiche", "type_danger_gold", "type_danger_pred", "match_type_danger",
    "allergenes_gold", "allergenes_pred", "resume_simple",
    "model", "prompt_version", "input_tokens", "output_tokens",
    "cache_read_input_tokens", "cache_creation_input_tokens", "error",
]

out_path = Path(f"evals/results/{SPLIT}_{PROMPT_VERSION}_{MODEL}.csv")
out_path.parent.mkdir(exist_ok=True)

done = set()
if out_path.exists():
    with open(out_path, encoding="utf-8-sig") as f:
        done = {r["numero_fiche"] for r in csv.DictReader(f, delimiter=";") if not r.get("error")}

mode = "a" if out_path.exists() else "w"
with open(out_path, mode, newline="", encoding="utf-8-sig") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
    if mode == "w":
        writer.writeheader()

    todo = [r for r in rows if r["numero_fiche"] not in done]
    print(f"{len(done)} déjà traitées, {len(todo)} à faire")

    for i, row in enumerate(todo, 1):
        try:
            result = extract_one(row, model=MODEL)
            match = result["type_danger"] == row["type_danger"]
            writer.writerow({
                "numero_fiche": row["numero_fiche"],
                "type_danger_gold": row["type_danger"],
                "type_danger_pred": result["type_danger"],
                "match_type_danger": match,
                "allergenes_gold": row["allergenes"],
                "allergenes_pred": result["allergenes"],
                "resume_simple": result["resume_simple"],
                "model": result["model"],
                "prompt_version": result["prompt_version"],
                "input_tokens": result["input_tokens"],
                "output_tokens": result["output_tokens"],
                "cache_read_input_tokens": result["cache_read_input_tokens"],
                "cache_creation_input_tokens": result["cache_creation_input_tokens"],
                "error": "",
            })
            print(f"{i}/{len(todo)} {row['numero_fiche']} gold={row['type_danger']:<35} pred={result['type_danger']:<35} {'OK' if match else 'FAIL'}")
        except Exception as e:
            writer.writerow({"numero_fiche": row["numero_fiche"], "error": str(e)[:200]})
            print(f"{i}/{len(todo)} {row['numero_fiche']} ERREUR: {e}")
        f.flush()

with open(out_path, encoding="utf-8-sig") as f:
    all_rows = [r for r in csv.DictReader(f, delimiter=";") if not r.get("error")]
n_match = sum(1 for r in all_rows if r["match_type_danger"] == "True")
print(f"\nExactitude type_danger : {n_match}/{len(all_rows)} ({100*n_match/len(all_rows):.1f}%)")
print(f"Résultats dans {out_path}")
