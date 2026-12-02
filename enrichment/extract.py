import os
from datetime import datetime, timezone
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from enrichment.schema import ExtractionRappel

load_dotenv()

PROMPT_VERSION = "v3"
PROMPT_PATH = Path(__file__).parent / "prompts" / f"extraction_{PROMPT_VERSION}.md"
SYSTEM_PROMPT = PROMPT_PATH.read_text(encoding="utf-8")

MODEL_HAIKU = "claude-haiku-5-5"
MODEL_SONNET = "claude-sonnet-5-5"

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def build_user_content(row: dict) -> str:
    return (
        f"categorie_produit: {row['categorie_produit']}\n"
        f"motif_rappel: {row['motif_rappel']}\n"
        f"risques_encourus: {row['risques_encourus']}\n"
        f"description_complementaire_risque: {row.get('description_complementaire_risque', '')}"
    )


def extract_one(row: dict, model: str = MODEL_HAIKU) -> dict:
    user_content = build_user_content(row)

    response = client.messages.parse(
        model=model,
        max_tokens=1024,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_content}],
        output_format=ExtractionRappel,
    )
    parsed = response.parsed_output

    return {
        "numero_fiche": row["numero_fiche"],
        "type_danger": parsed.type_danger if parsed else None,
        "allergenes": "|".join(parsed.allergenes) if parsed else "",
        "resume_simple": parsed.resume_simple if parsed else None,
        "model": model,
        "prompt_version": PROMPT_VERSION,
        "enriched_at": datetime.now(timezone.utc).isoformat(),
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "cache_read_input_tokens": response.usage.cache_read_input_tokens,
        "cache_creation_input_tokens": response.usage.cache_creation_input_tokens,
    }
