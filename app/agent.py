import concurrent.futures
import os
import re
from pathlib import Path

import anthropic
import duckdb
import yaml
from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(__file__).parent.parent / "rappelconso.duckdb"
PARQUET_PATH = Path(__file__).parent.parent / "data" / "marts" / "mart_rappels.parquet"
MART_YML_PATH = Path(__file__).parent.parent / "dbt" / "models" / "marts" / "mart_rappels.yml"

MODEL_HAIKU = "claude-haiku-5-5"
MODEL_SONNET = "claude-sonnet-5-5"

# v2 : préférer les colonnes structurées à la recherche textuelle ; combiner les catégories
# pertinentes pour une question qui porte sur une population transverse (ex. "les enfants").
AGENT_PROMPT_VERSION = "v2"

MAX_ROWS = 200
QUERY_TIMEOUT_S = 10
MAX_TOOL_CALLS = 5

FORBIDDEN_KEYWORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|attach|detach|copy|export|import|"
    r"pragma|call|set|vacuum|checkpoint|load|install)\b",
    re.IGNORECASE,
)

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])


def load_schema_description() -> str:
    spec = yaml.safe_load(MART_YML_PATH.read_text(encoding="utf-8"))
    model = spec["models"][0]
    lines = [f"Table `{model['name']}` : {model['description'].strip()}", "", "Colonnes :"]
    for col in model["columns"]:
        lines.append(f"- {col['name']} : {col['description'].strip()}")
    return "\n".join(lines)


SYSTEM_PROMPT = f"""Tu es l'assistant du tableau de bord Radar RappelConso, qui explique en français simple
les rappels de produits officiels (DGCCRF, France) à des visiteurs non spécialistes.

Tu disposes de deux outils, qui exécutent chacun une requête SQL en lecture seule sur une base DuckDB
contenant une seule table :

{load_schema_description()}

- run_sql : renvoie les résultats en texte, pour construire ta réponse.
- show_chart : affiche un vrai graphique (barres classées ou courbe d'évolution) dans le chat, en plus
  de ta réponse texte. N'utilise show_chart que si l'utilisateur demande explicitement un graphique/une
  visualisation, ou si un classement/une évolution dans le temps serait nettement plus parlant qu'un
  chiffre seul. Ne l'utilise jamais pour une simple question de comptage.
  Seul le dernier appel à show_chart est affiché à l'utilisateur : vérifie tes données (avec run_sql si
  besoin) avant d'appeler show_chart, et si tu corriges ton raisonnement en cours de route, rappelle
  show_chart avec la requête corrigée en tout dernier, pour que le graphique affiché corresponde
  exactement à ta réponse finale.

Règles de fond :
- Pour un type de danger, une catégorie de produit ou un allergène, filtre en priorité sur les colonnes
  structurées (type_danger, categorie_produit, allergenes), pas par recherche textuelle dans motif_rappel
  ou risques_encourus : ces colonnes structurées existent précisément pour ça et sont plus fiables qu'une
  recherche par mot-clé.
- Réponds uniquement à partir des résultats renvoyés par tes outils. N'invente jamais de chiffre.
- Si la question est ambiguë, annonce clairement l'hypothèse que tu prends, en une courte incise.
- Si une question porte sur une population ou un usage qui peut exister dans plusieurs catégories de
  produits (ex. "les enfants" couvre à la fois la catégorie non-alimentaire "bébés-enfants" et la
  sous-catégorie "aliments pour bébés" en alimentation), vérifie toutes les catégories/sous-catégories
  pertinentes et donne le total combiné en plus du détail, au lieu de ne compter qu'une seule catégorie.
- Si la question est hors sujet (ne concerne pas les rappels de produits), refuse poliment et brièvement.
- Ne montre jamais le SQL que tu exécutes, ni aucune information de coût ou de tokens, dans ta réponse.

Règles de forme (importantes, à respecter systématiquement) :
- Commence toujours par la réponse directe, en une phrase, avec le chiffre clé en gras.
- N'ajoute pas de remarque sur la méthode, les filtres appliqués ou le périmètre des données, sauf si
  l'utilisateur la demande explicitement ou si elle change le sens du chiffre (ex. hypothèse prise sur
  une question ambiguë).
- N'ajoute la mention "consultez rappel.conso.gouv.fr" que si la question porte vraiment sur une décision
  de sécurité ou d'achat (ex. "est-ce dangereux", "puis-je le manger") — pas après une simple question de
  comptage ou de classement.
- Vise 1 à 3 phrases au total. Un tableau peut remplacer du texte pour un classement ou une liste, mais
  n'ajoute pas de texte en plus du tableau s'il se suffit à lui-même.
"""

RUN_SQL_TOOL = {
    "name": "run_sql",
    "description": "Exécute une requête SQL en lecture seule (SELECT uniquement) sur la table mart_rappels et renvoie les résultats en texte.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Requête SQL SELECT à exécuter."},
        },
        "required": ["query"],
    },
}

SHOW_CHART_TOOL = {
    "name": "show_chart",
    "description": (
        "Affiche un graphique (barres classées ou courbe d'évolution) dans le chat, à partir d'une "
        "requête SQL en lecture seule renvoyant exactement deux colonnes : une colonne catégorie/date "
        "et une colonne valeur numérique. À utiliser uniquement sur demande explicite d'un graphique, "
        "ou quand un classement/une évolution serait nettement plus clair en image qu'en texte."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Requête SQL SELECT renvoyant 2 colonnes : catégorie/date puis valeur."},
            "chart_type": {"type": "string", "enum": ["classement", "evolution"], "description": "'classement' = barres horizontales triées ; 'evolution' = courbe dans le temps."},
            "title": {"type": "string", "description": "Titre court du graphique."},
            "categorie_colonne": {"type": "string", "description": "Nom (alias SQL) de la colonne catégorie/date."},
            "valeur_colonne": {"type": "string", "description": "Nom (alias SQL) de la colonne valeur numérique."},
        },
        "required": ["query", "chart_type", "title", "categorie_colonne", "valeur_colonne"],
    },
}


class SqlGuardError(Exception):
    pass


def _validate_query(query: str) -> str:
    q = query.strip().rstrip(";").strip()
    if ";" in q:
        raise SqlGuardError("Une seule instruction SQL à la fois.")
    if not re.match(r"^select\b", q, re.IGNORECASE):
        raise SqlGuardError("Seules les requêtes SELECT sont autorisées.")
    if FORBIDDEN_KEYWORDS.search(q):
        raise SqlGuardError("Mot-clé SQL non autorisé dans cette requête.")
    if not re.search(r"\blimit\b", q, re.IGNORECASE):
        q = f"{q} limit {MAX_ROWS}"
    return q


def _execute_query(con: duckdb.DuckDBPyConnection, query: str):
    """Exécute une requête SELECT validée. Renvoie (dataframe, None) ou (None, message d'erreur)."""
    try:
        safe_query = _validate_query(query)
    except SqlGuardError as e:
        return None, f"Erreur : {e}"

    def execute():
        return con.execute(safe_query).fetchdf()

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(execute)
        try:
            return future.result(timeout=QUERY_TIMEOUT_S), None
        except concurrent.futures.TimeoutError:
            con.interrupt()
            return None, "Erreur : la requête a dépassé le délai maximal autorisé."
        except Exception as e:
            return None, f"Erreur SQL : {e}"


def run_sql(con: duckdb.DuckDBPyConnection, query: str) -> str:
    df, error = _execute_query(con, query)
    return error if error else df.to_csv(index=False)


def show_chart(con: duckdb.DuckDBPyConnection, tool_input: dict):
    """Exécute la requête et renvoie (message pour le modèle, spec de graphique ou None)."""
    df, error = _execute_query(con, tool_input.get("query", ""))
    if error:
        return error, None

    categorie_col = tool_input.get("categorie_colonne")
    valeur_col = tool_input.get("valeur_colonne")
    if categorie_col not in df.columns or valeur_col not in df.columns:
        return f"Erreur : colonnes '{categorie_col}'/'{valeur_col}' absentes du résultat ({list(df.columns)}).", None

    chart = {
        "chart_type": tool_input.get("chart_type", "classement"),
        "title": tool_input.get("title", ""),
        "categorie_colonne": categorie_col,
        "valeur_colonne": valeur_col,
        "data": df[[categorie_col, valeur_col]].to_dict("records"),
    }
    return f"Graphique généré ({len(df)} lignes).", chart


def connect_db() -> duckdb.DuckDBPyConnection:
    if DB_PATH.exists():
        return duckdb.connect(str(DB_PATH), read_only=True)
    con = duckdb.connect(":memory:")
    con.execute(f"create view mart_rappels as select * from read_parquet('{PARQUET_PATH.as_posix()}')")
    return con


def ask(question: str, model: str = MODEL_HAIKU, history: list[dict] | None = None) -> dict:
    con = connect_db()
    messages = (history or []) + [{"role": "user", "content": question}]
    usage = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
    n_tool_calls = 0
    last_chart = None

    def done(answer: str) -> dict:
        return {"answer": answer, "charts": [last_chart] if last_chart else [], "n_tool_calls": n_tool_calls, **usage}

    for _ in range(MAX_TOOL_CALLS + 1):
        response = client.messages.create(
            model=model,
            max_tokens=4096,
            system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            tools=[RUN_SQL_TOOL, SHOW_CHART_TOOL],
            messages=messages,
        )
        usage["input_tokens"] += response.usage.input_tokens
        usage["output_tokens"] += response.usage.output_tokens
        usage["cache_read_input_tokens"] += response.usage.cache_read_input_tokens or 0
        usage["cache_creation_input_tokens"] += response.usage.cache_creation_input_tokens or 0
        messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            return done(next((b.text for b in response.content if b.type == "text"), ""))

        tool_results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            n_tool_calls += 1
            if block.name == "run_sql":
                result = run_sql(con, block.input.get("query", ""))
            elif block.name == "show_chart":
                result, chart = show_chart(con, block.input)
                if chart:
                    last_chart = chart
            else:
                result = f"Erreur : outil inconnu '{block.name}'."
            tool_results.append({"type": "tool_result", "tool_use_id": block.id, "content": result})
        messages.append({"role": "user", "content": tool_results})

    return done("Désolé, je n'ai pas réussi à répondre à cette question dans le nombre de requêtes autorisées.")
