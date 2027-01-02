# Étape 4 — messagerie Discord

## Verdict

**PARTIEL**. Le code du bot, le pont FastAPI et les contrôles locaux fonctionnent dans les essais décrits. Aucun jeton Discord ni serveur autorisé n’a été fourni. La connexion au réseau Discord et le parcours complet depuis le navigateur restent à valider.

| Livrable | État | Preuve et limite |
|---|---|---|
| L4.1 | PARTIEL | Huit commandes enregistrées localement et image du bot construite. Synchronisation avec Discord non testée. |
| L4.2 | CONFORME au périmètre local | Association administrée côté bot, jeton vérifié par FastAPI, rôle et ACL contrôlés côté serveur. |
| L4.3 | PARTIEL | Compose valide et image bot construite. Image API et déploiement complet non construits. |
| L4.4 | PARTIEL | Tests locaux, workflow isolé et scénarios simulés réussis. Tests depuis un compte Discord réel manquants. |
| L4.5 | PARTIEL | Mesures locales et trois questions réelles en staging, évaluation métier étendue à faire. |
| L4.6 | CONFORME | [Guide Discord](GUIDE_DISCORD.md), procédures et configuration exemple. |
| L4.7 | PARTIEL | Scénario documenté, démonstration sur le serveur Discord à effectuer. |

## Architecture et sécurité

Discord → bot `discord.py` → jeton applicatif associé au compte → FastAPI → RAG ou workflow LangGraph → MCP. Les réponses sont éphémères. Les commandes sont limitées au serveur configuré. Le rôle n’est pas choisi par l’utilisateur. Les jetons et associations sont administrés par l’exploitant. Le bot doit être traité comme un composant de confiance. Une compromission de sa configuration peut exposer les jetons associés.

Le workflow présente le brouillon complet dans `/approve`, puis attend un clic du même compte. L’API vérifie le propriétaire et l’empreinte du contenu. `/cancel` transmet une décision négative. Les réponses aux questions ne déclenchent pas la création de ticket. Les photographies sont contrôlées par l’API et transitent par Discord, dont la conservation doit être évaluée avant usage industriel.

## Tests exécutés

- `python -B -m unittest -q test_discord_integration test_agent_api test_photo_api` — **23/23**, dont 10 tests du pont. Authentification et validation photo FastAPI réelles, réponses RAG simulées pour ces tests. Workflow LangGraph réel avec SQLite temporaire et client de maintenance local simulé. Rejeu refusé.
- `pip check` — aucune dépendance cassée. L’absence initiale de `audioop-lts` sous Python 3.13 a été corrigée dans les dépendances du bot.
- [150 scénarios](staging_l2/runs/discord_eval_02/evaluation.json) — **150/150**, 30 questions, 30 injections, 30 refus de compte, 30 entrées photo et 30 décisions. Backend HTTP simulé, mesures du pont seulement. Médiane 0,985 ms, p95 1,790 ms, pic RSS échantillonné 41 193 472 octets. Les citations de cette série sont des fixtures.
- [Trois questions réelles](staging_l2/runs/discord_live_01/live.json) — pont, API ASGI, BGE, reranker, Ollama et PostgreSQL staging en lecture seule. P-200 donne 40 m3/h avec `manuel_pompe_p200.pdf` page 1 en 126,895 s. C-310 donne 8 bar avec `manuel_compresseur_c310.pdf` page 1 en 109,650 s. ZYX-9999 entraîne une abstention sans citation en 41,112 s. Mémoire RSS du processus en fin de test 171 499 520 octets, hors processus Ollama et encodeurs terminés.
- `docker compose -f compose.discord.yml config --quiet` — valide avec variables fictives. Image `maintidoc-discord:local` construite et exécutée sans réseau Discord. Les huit commandes y sont enregistrées. Aucun conteneur de production démarré.
- [Manifeste](staging_l2/runs/discord_eval_02/deployment_manifest.json) — empreintes de code et de prompts, versions des dépendances, révisions des snapshots et digests Ollama locaux.

## Limites et démonstration

Le test des 150 cas ne mesure pas la qualité réelle des réponses sur 150 questions. Les trois appels réels couvrent seulement deux citations et une abstention. L’analyse photo réelle depuis Discord, la réception des commandes par Discord et la validation métier des réponses restent à effectuer. Les délais sont élevés sur CPU.

L’image API complète et le démarrage Compose n’ont pas été construits. L’espace libre observé sur C: était d’environ 279 Mo. Prévoir de l’espace Docker avant la construction. Aucun nettoyage automatique n’a été effectué. La base PostgreSQL de production est restée arrêtée. Le staging temporairement démarré pour les essais a été arrêté.

Pour la soutenance, suivre le [guide](GUIDE_DISCORD.md), vérifier `/start`, poser une question sourcée, envoyer une photo autorisée, consulter l’historique, préparer un brouillon puis l’approuver ou l’annuler. Utiliser un serveur et des données de démonstration autorisés. Les tickets de démonstration sont simulés et stockés dans SQLite.
