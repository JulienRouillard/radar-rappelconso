# Radar RappelConso

Application web publique (tableau de bord + chat en français) sur les rappels de produits RappelConso,
avec un pipeline dbt + DuckDB enrichi par un LLM. Projet portfolio de Julien (Data Analyst / Analytics Engineer).

**Cahier des charges complet : [docs/brief.md](docs/brief.md)** (document de travail local, non versionné). Le lire pour toute question de périmètre, de phase ou d'architecture.

## Règles de travail (strictes)

1. **Une étape à la fois.** Une étape = une commande ou une action. Attendre le résultat de Julien avant de continuer. Ne pas empiler les commandes ni anticiper la suite.
2. **Expliquer avant de coder** : dire en 2-3 phrases ce qu'on va faire et pourquoi.
3. **Modifications ciblées**, pas de réécriture complète de fichier.
4. **SQL concis**, le moins de CTE possible.
5. **Windows / PowerShell** : donner les commandes pour PowerShell.
6. **Textes rédactionnels** (README public, post LinkedIn, textes de l'appli) : proposer un plan et des points à couvrir. Julien les écrit lui-même.
7. **Aucun secret dans Git** : clé API dans `.env` (local), `st.secrets` (Streamlit), GitHub Secrets (Actions).
8. **Avant tout appel API payant en masse** (batch, évaluation complète) : estimer le coût et attendre le feu vert.
9. **Journal de bord** `docs/journal.md` à mettre à jour après chaque étape importante (format : brief §10).
10. **Ne jamais inventer les noms de colonnes** de la source : les vérifier.

## Stack

Python 3.11+ avec `uv` · DuckDB · dbt-core + dbt-duckdb · SDK `anthropic` (Haiku 5.5 par défaut, Sonnet 5.5 pour les comparaisons)
· Streamlit + Plotly · MLflow (local) · GitHub Actions · ruff, pytest · MCP : `mcp-server-motherduck` (lecture seule), `dbt-mcp`.
