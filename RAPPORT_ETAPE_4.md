# Rapport de l’étape 4 — application, sécurité et déploiement

## Verdict : PARTIEL

Streamlit, FastAPI et Docker Compose sont présents. L’application peut utiliser les chemins de démonstration documentaires, photo et tickets. Aucun test de service n’a pu être relancé dans cette intervention : Python a été refusé et les ports locaux PostgreSQL/Ollama étaient injoignables depuis la session.

| Domaine | État | Limite ou preuve |
|---|---|---|
| FastAPI | `/health`, `/ask`, `/ask-photo` et `/image` présents. `/ask` renvoie maintenant une erreur générique au client au lieu de transmettre le détail d’exception. | L’API et PostgreSQL n’ont pas été relancés ici. Le rôle reste fourni par le client, donc il ne constitue pas une authentification. |
| Streamlit | Interface textuelle, photo avec aperçu, description manuelle facultative et onglet de tickets présents. | Les parcours UI récents n’ont pas été exécutés dans un navigateur ou AppTest cette session. |
| PGVector | Compose conserve PostgreSQL/pgvector et le volume nommé `pgdata`. Les paramètres PostgreSQL acceptent maintenant `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD` et `PGDATABASE`. | Le conteneur et la persistance courante ne sont pas vérifiés. Les valeurs par défaut `rag`/`ragdb` sont des paramètres de démonstration, pas des secrets de production. |
| Secrets | `data/.maint_secret` et `data/maintenance.db` sont ignorés par Git. Les connexions PostgreSQL peuvent être configurées par environnement. | Authentification utilisateur, gestion de secrets de déploiement et rotation restent à définir. |
| Déploiement | Compose démarre uniquement la base PostgreSQL. Les commandes API et Streamlit sont documentées dans `README.md`. | Pas de Dockerfile ni de services applicatifs/API dans Compose. Telegram/Discord ne sont pas implémentés. |
| Tests | Tests API, photo, Streamlit, MCP et workflow existent ou sont documentés dans les rapports. | Les modifications récentes restent non validées par exécution dans cette session. |

## Démarrage local

Avec PostgreSQL et Ollama déjà installés, démarrer la base existante sans supprimer son volume :

```powershell
Set-Location D:\projetAG
docker compose up -d db
```

Puis, dans deux terminaux PowerShell distincts :

```powershell
Set-Location D:\projetAG
.\venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

```powershell
Set-Location D:\projetAG
$env:MAINTIDOC_API_URL = "http://127.0.0.1:8000"
.\venv\Scripts\python.exe -m streamlit run app.py
```

Ces commandes sont documentées; elles n’ont pas été exécutées ici.
