import hashlib
import os
import sys
import time
from datetime import datetime, timezone

import duckdb
from dotenv import load_dotenv
from pydantic import TypeAdapter

import anthropic
from anthropic.lib._parse._transform import transform_schema

from enrichment.extract import MODEL_HAIKU, PROMPT_VERSION, SYSTEM_PROMPT, build_user_content
from enrichment.schema import ExtractionRappel

load_dotenv()

DB_PATH = "rappelconso.duckdb"
MAX_TOKENS = 2048
OUTPUT_FORMAT = {"type": "json_schema", "schema": transform_schema(TypeAdapter(ExtractionRappel).json_schema())}

# tarifs Haiku 5.5, Batch API (moitie prix), par million de tokens
PRICE_INPUT = 0.05
PRICE_OUTPUT = 0.25
PRICE_CACHE_READ = 0.005
PRICE_CACHE_WRITE = 0.0625

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def safe_custom_id(numero_fiche: str) -> str:
    return hashlib.sha256(numero_fiche.encode("utf-8")).hexdigest()


def content_hash(row: dict) -> str:
    raw = "|".join([
        row["categorie_produit"] or "",
        row["motif_rappel"] or "",
        row["risques_encourus"] or "",
        row["description_complementaire_risque"] or "",
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_todo(con: duckdb.DuckDBPyConnection, limit: int | None) -> list[dict]:
    con.execute("create schema if not exists enrichment")
    con.execute("""
        create table if not exists enrichment.rappels_enrichis (
            numero_fiche varchar primary key,
            type_danger varchar,
            allergenes varchar,
            resume_simple varchar,
            model varchar,
            prompt_version varchar,
            content_hash varchar,
            enriched_at timestamp,
            input_tokens integer,
            output_tokens integer,
            cache_read_input_tokens integer,
            cache_creation_input_tokens integer
        )
    """)
    rows = con.execute("""
        select numero_fiche, categorie_produit, motif_rappel, risques_encourus, description_complementaire_risque
        from stg_rappels
    """).fetchall()
    cols = ["numero_fiche", "categorie_produit", "motif_rappel", "risques_encourus", "description_complementaire_risque"]
    rows = [dict(zip(cols, r)) for r in rows]

    existing = {
        r[0]: (r[1], r[2])
        for r in con.execute("select numero_fiche, content_hash, prompt_version from enrichment.rappels_enrichis").fetchall()
    }

    todo = [r for r in rows if existing.get(r["numero_fiche"]) != (content_hash(r), PROMPT_VERSION)]
    return todo[:limit] if limit else todo


def submit_batch(todo: list[dict], model: str) -> str:
    requests = [
        {
            "custom_id": safe_custom_id(row["numero_fiche"]),
            "params": {
                "model": model,
                "max_tokens": MAX_TOKENS,
                "system": [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
                "messages": [{"role": "user", "content": build_user_content(row)}],
                "output_config": {"format": OUTPUT_FORMAT},
            },
        }
        for row in todo
    ]
    batch = client.messages.batches.create(requests=requests)
    print(f"Batch {batch.id} soumis ({len(requests)} fiches)")
    return batch.id


def wait_for_batch(batch_id: str, poll_interval: int) -> None:
    while True:
        batch = client.messages.batches.retrieve(batch_id)
        counts = batch.request_counts
        print(f"  {batch.processing_status} : traitement={counts.processing} ok={counts.succeeded} erreur={counts.errored}")
        if batch.processing_status == "ended":
            return
        time.sleep(poll_interval)


def collect_results(con: duckdb.DuckDBPyConnection, todo_by_id: dict, batch_id: str, model: str) -> None:
    rows_by_hash = {safe_custom_id(row["numero_fiche"]): row for row in todo_by_id.values()}
    n_ok, n_err = 0, 0
    cost = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0}
    now = datetime.now(timezone.utc)

    for item in client.messages.batches.results(batch_id):
        row = rows_by_hash[item.custom_id]
        if item.result.type != "succeeded":
            n_err += 1
            print(f"  {item.custom_id} : {item.result.type}")
            continue

        message = item.result.message
        usage = message.usage
        cost["input"] += usage.input_tokens
        cost["output"] += usage.output_tokens
        cost["cache_read"] += usage.cache_read_input_tokens or 0
        cost["cache_write"] += usage.cache_creation_input_tokens or 0

        try:
            text_block = next(b for b in message.content if b.type == "text")
            parsed = ExtractionRappel.model_validate_json(text_block.text)
        except (StopIteration, ValueError) as e:
            n_err += 1
            print(f"  {row['numero_fiche']} : reponse illisible ({e})")
            continue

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
                row["numero_fiche"], parsed.type_danger, "|".join(parsed.allergenes), parsed.resume_simple,
                model, PROMPT_VERSION, content_hash(row), now,
                usage.input_tokens, usage.output_tokens, usage.cache_read_input_tokens, usage.cache_creation_input_tokens,
            ],
        )
        n_ok += 1

    print(f"\n{n_ok} fiches enrichies, {n_err} erreurs")
    total_cost = (
        cost["input"] * PRICE_INPUT + cost["output"] * PRICE_OUTPUT
        + cost["cache_read"] * PRICE_CACHE_READ + cost["cache_write"] * PRICE_CACHE_WRITE
    ) / 1_000_000
    print(
        f"tokens : input={cost['input']} output={cost['output']} "
        f"cache_read={cost['cache_read']} cache_write={cost['cache_write']}"
    )
    print(f"cout de ce batch (tarifs Batch API) : {total_cost:.4f} $")


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else None
    model = sys.argv[2] if len(sys.argv) > 2 else MODEL_HAIKU

    con = duckdb.connect(DB_PATH)
    todo = get_todo(con, limit)
    print(f"{len(todo)} fiches a enrichir (modele={model}, prompt={PROMPT_VERSION})")
    if not todo:
        sys.exit()

    todo_by_id = {row["numero_fiche"]: row for row in todo}
    batch_id = submit_batch(todo, model)
    wait_for_batch(batch_id, poll_interval=30)
    collect_results(con, todo_by_id, batch_id, model)
