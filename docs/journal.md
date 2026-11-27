# Journal de bord

## 2026-11-26 — Phase 0 : mise en place

- **Fait :**
  - Dépôt GitHub public `radar-rappelconso`, projet Python géré par `uv` (Python 3.12, `pyproject.toml`, `uv.lock`).
  - `CLAUDE.md` court : règles de travail et stack, pour cadrer Claude Code dès le démarrage.
  - Garde-fous anti-secret : `.gitignore` (toutes les variantes de `.env`, secrets Streamlit, base DuckDB), `.env.example` sans valeur, hook `pre-commit` versionné (`.githooks/`) qui bloque les clés API et les fichiers `.env`.
  - `.gitattributes` : fins de ligne LF forcées.
  - Clé API créée, appel test réussi avec Haiku 5.5 via le SDK `anthropic`.
- **Décisions (et pourquoi) :**
  - **Hook anti-secret testé sur 4 cas** (fichiers légitimes, fausse clé dans un script, clé écrite en dur, `.env` forcé) : le `.gitignore` seul ne protège pas d'une clé collée dans un script ou un notebook.
  - **Fins de ligne LF imposées** : sous Windows, une conversion en CRLF casserait la ligne `#!/bin/sh` du hook, qui cesserait de s'exécuter sans aucun message. Le garde-fou disparaîtrait en silence.
  - **Une clé API par environnement** (dev local maintenant ; GitHub Actions et Streamlit en phase 6) : une clé compromise se révoque sans casser le reste, et la consommation se suit par usage.
  - **Clé API dans `.env` plutôt que la connexion via la CLI `ant`** : le cloud (Actions, Streamlit) exige de toute façon une clé, donc un seul mécanisme d'authentification partout.
  - **Serveurs MCP reportés** : DuckDB sera branché en phase 1 (quand la base contiendra les données brutes), dbt en phase 2 (après `dbt init`). Les brancher sur une base vide ne prouverait rien.
- **Chiffre clé :** hook anti-secret, 4 tests sur 4 conformes.
- **Ce que l'IA a bien fait / là où il a fallu corriger :**
  - Bien fait : a repéré que le hook risquait de cesser de fonctionner en silence à cause des fins de ligne Windows ; a vérifié le format de la clé API sans jamais l'afficher ; a inspecté le dossier `.vscode/` apparu en cours de route avant de décider de l'exclure.
  - À corriger : avait annoncé que `uv init --bare` créait `.python-version`, ce qui est faux (il fallait ajouter `--pin-python`) ; erreur repérée et corrigée dans la foulée.
