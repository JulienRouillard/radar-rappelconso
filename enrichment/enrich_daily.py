import sys
from datetime import datetime, timezone
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).parent.parent))

from enrichment.extract import MODEL_HAIKU, PROMPT_VERSION, extract_one
from enrichment.run_batch import DB_PATH, collect_results, content_hash, get_todo, submit_batch, wait_for_batch

# Au-delà de ce volume (ex. premier run sans cache GitHub Actions), l'API Batch (moitié prix)
# devient plus adaptée que la boucle synchrone prévue pour le petit volume quotidien habituel.
BATCH_THRESHOLD = 100


def enrich_sync(con: duckdb.DuckDBPyConnection, todo: list[dict]) -> None:
    for i, row in enumerate(todo, 1):
        result = extract_one(row, model=MODEL_HAIKU)
        con.execute(
            """
            insert into enrichment.rappels_enrichis
            values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            on conflict (numero_fiche) do update set
                type_danger = excluded.type_danger, allergenes = excluded.allergenes,
                resume_simple = excluded.resume_simple, model = excluded.model,
                prompt_version = excluded.prompt_version, content_hash = excluded.content_hash,
                enriched_at = excluded.enriched_at, input_tokens = excluded.input_tokens,
                output_tokens = excluded.output_tokens, cache_read_input_tokens = excluded.cache_read_input_tokens,
                cache_creation_input_tokens = excluded.cache_creation_input_tokens
            """,
            [
                row["numero_fiche"], result["type_danger"], result["allergenes"], result["resume_simple"],
                result["model"], result["prompt_version"], content_hash(row), datetime.now(timezone.utc),
                result["input_tokens"], result["output_tokens"],
                result["cache_read_input_tokens"], result["cache_creation_input_tokens"],
            ],
        )
        print(f"{i}/{len(todo)} {row['numero_fiche']} -> {result['type_danger']}")


if __name__ == "__main__":
    con = duckdb.connect(str(DB_PATH))
    todo = get_todo(con, limit=None)
    print(f"{len(todo)} fiches à enrichir (modèle={MODEL_HAIKU}, prompt={PROMPT_VERSION})")

    if not todo:
        sys.exit()
    elif len(todo) > BATCH_THRESHOLD:
        print(f"Volume > {BATCH_THRESHOLD} : passage par l'API Batch.")
        todo_by_id = {row["numero_fiche"]: row for row in todo}
        batch_id = submit_batch(todo, MODEL_HAIKU)
        wait_for_batch(batch_id, poll_interval=30)
        collect_results(con, todo_by_id, batch_id, MODEL_HAIKU)
    else:
        enrich_sync(con, todo)
