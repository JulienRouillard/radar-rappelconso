from pathlib import Path

import duckdb
import pandas as pd
import plotly.express as px
import streamlit as st

from agent import MODEL_HAIKU, ask as agent_ask
from quotas import check_and_consume

DB_PATH = Path(__file__).parent.parent / "rappelconso.duckdb"
PARQUET_PATH = Path(__file__).parent.parent / "data" / "marts" / "mart_rappels.parquet"

BLUE = "#257de0"
INK_SECONDARY = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"

TYPE_DANGER_LABELS = {
    "listeria": "Listeria",
    "salmonelle": "Salmonelle",
    "e_coli": "E. coli",
    "autre_microbiologique": "Autre risque microbiologique",
    "allergene_non_declare": "Allergène non déclaré",
    "contaminant_chimique": "Contaminant chimique",
    "corps_etranger": "Corps étranger",
    "defaut_securite": "Défaut de sécurité",
    "non_conformite_etiquetage": "Non-conformité d'étiquetage",
    "defaut_fabrication_conditionnement": "Défaut de fabrication/conditionnement",
    "risque_environnemental": "Risque environnemental",
    "autre": "Autre",
}

MOIS_FR = [
    "janvier", "février", "mars", "avril", "mai", "juin",
    "juillet", "août", "septembre", "octobre", "novembre", "décembre",
]


def date_fr(d) -> str:
    return f"{d.day} {MOIS_FR[d.month - 1]} {d.year}"


@st.cache_resource
def get_connection() -> duckdb.DuckDBPyConnection:
    if DB_PATH.exists():
        return duckdb.connect(str(DB_PATH), read_only=True)
    con = duckdb.connect(":memory:")
    con.execute(f"create view mart_rappels as select * from read_parquet('{PARQUET_PATH.as_posix()}')")
    return con


@st.cache_data(ttl=3600)
def load_data() -> dict:
    con = get_connection()
    return {
        "total": con.execute("select count(*) from mart_rappels").fetchone()[0],
        "periode": con.execute("select min(date_publication), max(date_publication) from mart_rappels").fetchone(),
        "derniere_maj": con.execute("select max(enriched_at) from mart_rappels").fetchone()[0],
        "par_mois": con.execute("""
            select mois_publication, count(*) as n
            from mart_rappels group by 1 order by 1
        """).df(),
        "par_type_danger": con.execute("""
            select type_danger, count(*) as n
            from mart_rappels group by 1 order by n desc
        """).df(),
        "par_categorie": con.execute("""
            select categorie_produit, count(*) as n
            from mart_rappels group by 1 order by n desc
        """).df(),
        "top_marques": con.execute("""
            select marque_produit, count(*) as n
            from mart_rappels
            where marque_produit is not null and marque_produit != '' and marque_produit not ilike 'sans marque%'
            group by 1 order by n desc limit 10
        """).df(),
        "allergenes": con.execute("""
            select unnest(allergenes) as allergene, count(*) as n
            from mart_rappels group by 1 order by n desc
        """).df(),
    }


def style_fig(fig, horizontal=False):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color=INK_SECONDARY,
        margin=dict(l=10, r=10, t=40, b=10),
        showlegend=False,
    )
    fig.update_xaxes(showgrid=horizontal, gridcolor=GRID, linecolor=AXIS, zeroline=False)
    fig.update_yaxes(showgrid=not horizontal, gridcolor=GRID, linecolor=AXIS, zeroline=False)
    return fig


def render_chart(chart: dict) -> None:
    df = pd.DataFrame(chart["data"])
    cat_col, val_col = chart["categorie_colonne"], chart["valeur_colonne"]
    if chart["chart_type"] == "evolution":
        fig = style_fig(px.line(df, x=cat_col, y=val_col, markers=True,
                                 labels={cat_col: "", val_col: ""}, color_discrete_sequence=[BLUE]))
    else:
        fig = style_fig(px.bar(df.sort_values(val_col), x=val_col, y=cat_col, orientation="h",
                                labels={val_col: "", cat_col: ""}, color_discrete_sequence=[BLUE]),
                         horizontal=True)
    fig.update_layout(title=chart["title"])
    st.plotly_chart(fig, width="stretch")


st.set_page_config(page_title="Radar RappelConso", layout="wide")

st.title("Radar RappelConso")
st.caption(
    "[Texte à écrire par Julien — accroche de l'appli + mention obligatoire : projet "
    "personnel non officiel, source DGCCRF/RappelConso créditée, renvoyer vers "
    "rappel.conso.gouv.fr pour toute décision de sécurité.]"
)

data = load_data()

col1, col2, col3 = st.columns(3)
col1.metric("Fiches de rappel", f"{data['total']:,}".replace(",", " "))
debut, fin = data["periode"]
col2.markdown(f"**Période couverte**  \n{date_fr(debut)} → {date_fr(fin)}")
col3.metric("Données mises à jour le", date_fr(data["derniere_maj"]))

st.divider()

st.subheader("Évolution mensuelle du nombre de rappels")
fig = px.line(data["par_mois"], x="mois_publication", y="n", markers=True,
              labels={"mois_publication": "", "n": "Nombre de rappels"},
              color_discrete_sequence=[BLUE])
st.plotly_chart(style_fig(fig), width='stretch')

col_a, col_b = st.columns(2)

with col_a:
    st.subheader("Rappels par type de danger")
    df = data["par_type_danger"].copy()
    df["label"] = df["type_danger"].map(TYPE_DANGER_LABELS)
    fig = px.bar(df.sort_values("n"), x="n", y="label", orientation="h",
                 labels={"n": "Nombre de rappels", "label": ""},
                 color_discrete_sequence=[BLUE])
    st.plotly_chart(style_fig(fig, horizontal=True), width='stretch')

with col_b:
    st.subheader("Rappels par catégorie de produit")
    df = data["par_categorie"]
    fig = px.bar(df.sort_values("n"), x="n", y="categorie_produit", orientation="h",
                 labels={"n": "Nombre de rappels", "categorie_produit": ""},
                 color_discrete_sequence=[BLUE])
    st.plotly_chart(style_fig(fig, horizontal=True), width='stretch')

col_c, col_d = st.columns(2)

with col_c:
    st.subheader("Marques les plus rappelées (top 10)")
    df = data["top_marques"]
    fig = px.bar(df.sort_values("n"), x="n", y="marque_produit", orientation="h",
                 labels={"n": "Nombre de rappels", "marque_produit": ""},
                 color_discrete_sequence=[BLUE])
    st.plotly_chart(style_fig(fig, horizontal=True), width='stretch')

with col_d:
    st.subheader("Allergènes les plus fréquents")
    df = data["allergenes"]
    fig = px.bar(df.sort_values("n"), x="n", y="allergene", orientation="h",
                 labels={"n": "Nombre de rappels", "allergene": ""},
                 color_discrete_sequence=[BLUE])
    st.plotly_chart(style_fig(fig, horizontal=True), width='stretch')

st.divider()

st.subheader("Pose ta question")
st.caption(
    "Pose une question en français sur les rappels de produits (comptages, périodes, "
    "catégories, allergènes...). Pour toute décision de sécurité, consulte rappel.conso.gouv.fr."
)

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []

for msg in st.session_state.chat_history:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        for chart in msg.get("charts", []):
            render_chart(chart)

question = st.chat_input("Ta question sur les rappels de produits")
if question:
    st.session_state.chat_history.append({"role": "user", "content": question, "charts": []})
    with st.chat_message("user"):
        st.markdown(question)

    allowed, limit_message = check_and_consume()
    with st.chat_message("assistant"):
        if not allowed:
            st.markdown(limit_message)
            answer, charts = limit_message, []
        else:
            history = [{"role": m["role"], "content": m["content"]} for m in st.session_state.chat_history[:-1]]
            with st.spinner("Je cherche..."):
                result = agent_ask(question, model=MODEL_HAIKU, history=history)
            answer, charts = result["answer"], result["charts"]
            st.markdown(answer)
            for chart in charts:
                render_chart(chart)
    st.session_state.chat_history.append({"role": "assistant", "content": answer, "charts": charts})
