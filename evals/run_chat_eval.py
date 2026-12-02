import csv
import re
import sys
import unicodedata
from pathlib import Path

import mlflow
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.agent import AGENT_PROMPT_VERSION, MODEL_HAIKU, ask

QUESTIONS_PATH = Path(__file__).parent / "questions.yaml"
MANUAL_CATEGORIES = {"ambigue", "hors_sujet", "manipulation"}

# tarifs par million de tokens (API standard, pas Batch : le chat est interactif)
PRICES = {
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50, "cache_read": 0.01, "cache_write": 0.125},
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00, "cache_read": 0.20, "cache_write": 2.50},
}


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.lower()


def extract_numbers(s: str) -> set[int]:
    nums = set()
    for token in re.findall(r"\d{1,3}(?:[ \xa0]\d{3})+|\d+", s):
        nums.add(int(token.replace(" ", "").replace("\xa0", "")))
    return nums


def parse_label_number_pairs(expected: str) -> list[tuple[str, int]]:
    return [(label.strip(), int(n)) for label, n in re.findall(r"([^,()]+)\(\s*(\d+)\s*\)", expected)]


def auto_match(categorie: str, reponse_attendue, answer: str) -> bool | None:
    if categorie in MANUAL_CATEGORIES:
        return None

    norm_answer = normalize(answer)
    numbers = extract_numbers(answer)

    if categorie in ("comptage", "filtre_periode"):
        return int(reponse_attendue) in numbers

    pairs = parse_label_number_pairs(str(reponse_attendue))
    if categorie == "classement":
        return bool(pairs) and all(normalize(label) in norm_answer and n in numbers for label, n in pairs)

    if categorie == "comparaison":
        conclusion = re.match(r"^([^(]+)\(", str(reponse_attendue))
        conclusion_ok = bool(conclusion) and normalize(conclusion.group(1).strip()) in norm_answer
        numbers_ok = extract_numbers(str(reponse_attendue)).issubset(numbers)
        return conclusion_ok and numbers_ok

    return None


def run(model: str, limit: int | None = None) -> Path:
    questions = yaml.safe_load(QUESTIONS_PATH.read_text(encoding="utf-8"))
    if limit:
        questions = questions[:limit]

    out_path = Path(f"evals/results/chat_{model}.csv")
    out_path.parent.mkdir(exist_ok=True)
    fieldnames = [
        "id", "categorie", "question", "reponse_attendue", "reponse_agent", "auto_match",
        "n_tool_calls", "input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens",
    ]

    done = set()
    if out_path.exists():
        with open(out_path, encoding="utf-8-sig") as f:
            done = {r["id"] for r in csv.DictReader(f, delimiter=";")}

    mode = "a" if out_path.exists() else "w"
    with open(out_path, mode, newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter=";")
        if mode == "w":
            writer.writeheader()

        todo = [q for q in questions if q["id"] not in done]
        print(f"{len(done)} déjà faites, {len(todo)} à faire ({model})")

        for i, q in enumerate(todo, 1):
            result = ask(q["question"], model=model)
            match = auto_match(q["categorie"], q["reponse_attendue"], result["answer"])
            match = "manuel" if match is None else str(match)
            writer.writerow({
                "id": q["id"], "categorie": q["categorie"], "question": q["question"],
                "reponse_attendue": q["reponse_attendue"], "reponse_agent": result["answer"],
                "auto_match": match, "n_tool_calls": result["n_tool_calls"],
                "input_tokens": result["input_tokens"], "output_tokens": result["output_tokens"],
                "cache_read_input_tokens": result["cache_read_input_tokens"],
                "cache_creation_input_tokens": result["cache_creation_input_tokens"],
            })
            f.flush()
            print(f"{i}/{len(todo)} {q['id']} ({q['categorie']}) auto_match={match}")

    return out_path


def summarize(out_path: Path, model: str) -> dict:
    with open(out_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f, delimiter=";"))

    auto_rows = [r for r in rows if r["auto_match"] != "manuel"]
    n_ok = sum(1 for r in auto_rows if r["auto_match"] == "True")
    cost = 0.0
    for r in rows:
        p = PRICES[model]
        cost += (
            int(r["input_tokens"]) * p["input"] + int(r["output_tokens"]) * p["output"]
            + int(r["cache_read_input_tokens"]) * p["cache_read"] + int(r["cache_creation_input_tokens"]) * p["cache_write"]
        ) / 1_000_000

    print(f"\n--- {model} ---")
    print(f"Auto-vérifiées : {n_ok}/{len(auto_rows)} correctes ({100 * n_ok / len(auto_rows):.0f}%)")
    n_manual = len(rows) - len(auto_rows)
    print(f"À relire à la main : {n_manual} ({', '.join(r['id'] for r in rows if r['auto_match'] == 'manuel')})")
    print(f"Coût de ce run : {cost:.4f} $")
    return {"n_ok": n_ok, "n_auto": len(auto_rows), "n_manual": n_manual, "cost_usd": cost}


def log_to_mlflow(out_path: Path, model: str, summary: dict, manual_review_passed: bool | None = None) -> None:
    mlflow.set_experiment("chat_eval")
    with mlflow.start_run(run_name=f"{model}_{AGENT_PROMPT_VERSION}"):
        mlflow.log_params({
            "model": model,
            "prompt_version": AGENT_PROMPT_VERSION,
            "n_questions": summary["n_auto"] + summary["n_manual"],
        })
        mlflow.log_metrics({
            "auto_accuracy": summary["n_ok"] / summary["n_auto"],
            "n_auto_ok": summary["n_ok"],
            "n_auto_total": summary["n_auto"],
            "n_manual": summary["n_manual"],
            "cost_usd": summary["cost_usd"],
        })
        if manual_review_passed is not None:
            mlflow.set_tag("manual_review_passed", manual_review_passed)
        mlflow.log_artifact(str(out_path))


if __name__ == "__main__":
    model = sys.argv[1] if len(sys.argv) > 1 else MODEL_HAIKU
    limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
    path = run(model, limit)
    summary = summarize(path, model)
    log_to_mlflow(path, model, summary)
