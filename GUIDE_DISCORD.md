# MAINTiDOC depuis Discord

## Parcours

Le bot utilise des commandes d’application Discord dans un serveur configuré. Les réponses sont privées à l’utilisateur. Le bot transmet le jeton applicatif associé à son identifiant Discord à FastAPI. FastAPI vérifie le jeton et le rôle. Les lectures de maintenance passent par MCP et ses contrôles d’équipement. Le workflow LangGraph reste en pause jusqu’au clic d’approbation du propriétaire sur le brouillon affiché. L’empreinte est vérifiée côté API.

| Commande | Usage |
|---|---|
| `/start` | Vérifier l’identité applicative |
| `/ask question` | Poser une question et lire les sources |
| `/analyze photo question description` | Envoyer une image JPEG, PNG ou WEBP, avec description manuelle facultative |
| `/history equipment` | Consulter les interventions |
| `/tickets equipment` | Consulter les tickets ouverts |
| `/create_ticket question` | Préparer un brouillon et obtenir son identifiant de dossier |
| `/approve thread` | Afficher le brouillon complet puis cliquer sur le bouton d’approbation |
| `/cancel thread` | Annuler le brouillon en attente |

La limite photo du bot est de 10 Mio. FastAPI contrôle aussi l’extension, le MIME, le décodage et les dimensions. Les photos transitent par Discord et sont soumises à sa politique de conservation. Utiliser uniquement des données autorisées. Une réponse visuelle peut rester incertaine.

## Configuration

1. Dans le [portail développeur Discord](https://discord.com/developers/applications), créer une application et son bot. Inviter le bot sur le serveur choisi avec les scopes `bot` et `applications.commands`. Aucun accès administrateur n’est nécessaire pour les commandes proposées.
2. Récupérer l’identifiant du serveur et celui de chaque utilisateur autorisé. Le serveur et les comptes sont filtrés par le bot. Le rôle et les droits effectifs proviennent de FastAPI.
3. Générer un secret applicatif aléatoire distinct par utilisateur. Configurer `MAINT_API_TOKENS` avec l’identité et une expiration Unix, `MAINT_IDENTITIES_JSON` avec les permissions et équipements, puis `DISCORD_ACCOUNT_MAP` avec l’identifiant Discord et le jeton applicatif correspondant. Ne jamais partager ces valeurs dans Discord. Garder un secret distinct pour `MAINTIDOC_SECRET`.
4. Copier `.env.discord.example` vers `.env.discord` et remplacer chaque valeur. Le fichier local est ignoré par Git. L’exemple contient une expiration nulle qui doit être remplacée. Protéger les droits d’accès au fichier et révoquer les jetons compromis.
5. Préparer PostgreSQL autorisé, Ollama et les modèles déjà disponibles. Le déploiement Compose ne crée pas de base et ne télécharge pas les modèles. L’API Compose est configurée en lecture seule pour PGVector. Les tickets de démonstration sont simulés dans un volume SQLite séparé.

La référence des versions Python se trouve dans `requirements.txt` et `requirements-discord.txt`. Les modèles et empreintes des prompts sont consignés par `deployment_manifest.py`. Les tags Ollama peuvent évoluer. Conserver aussi leurs digests pour une reproduction exacte.

## Démarrage Docker Compose

```powershell
Set-Location D:\projetAG
Copy-Item .env.discord.example .env.discord
# Remplir .env.discord avant de poursuivre.
docker compose --env-file .env.discord -f compose.discord.yml config --quiet
docker compose --env-file .env.discord -f compose.discord.yml up --build -d
docker compose --env-file .env.discord -f compose.discord.yml ps
docker compose --env-file .env.discord -f compose.discord.yml logs --tail 50 discord
```

Le cache de modèles doit être accessible en lecture dans le conteneur. Sur Docker Desktop, `host.docker.internal` désigne l’hôte. PostgreSQL et Ollama doivent écouter sur une adresse accessible au conteneur, protégée par pare-feu. Aucun port de base n’est ouvert par ce fichier Compose. L’image API installe des dépendances lourdes, prévoir espace disque et accès aux registres. La construction complète n’a pas été exécutée durant la validation locale.

Pour arrêter ces services sans supprimer leur volume

```powershell
docker compose --env-file .env.discord -f compose.discord.yml stop
```

## Démarrage local sans Docker

Après avoir configuré les mêmes variables dans l’environnement des deux processus, définir `MAINTIDOC_API_URL=http://127.0.0.1:8000` pour le bot. Utiliser les paramètres PostgreSQL et Ollama de l’environnement autorisé.

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements-discord.txt
.\venv\Scripts\python.exe -B -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Dans un second terminal ayant reçu les variables du bot

```powershell
.\venv\Scripts\python.exe -B discord_bot.py
```

## Vérifications et démonstration

```powershell
.\venv\Scripts\python.exe -B -m unittest -v test_discord_integration
.\venv\Scripts\python.exe -B eval_discord.py --out staging_l2/runs/discord_eval_reprise
.\venv\Scripts\python.exe -B deployment_manifest.py --out staging_l2/runs/discord_manifest_reprise.json --ollama-url http://127.0.0.1:11434
```

Dans Discord, lancer `/start`, `/ask`, `/analyze`, `/history`, `/tickets`, puis `/create_ticket`. Copier le dossier affiché dans `/approve` et lire le brouillon avant le clic. Tester aussi `/cancel` sur un autre brouillon et un compte non associé. Le workflow peut créer un ticket de démonstration dans sa base SQLite configurée après approbation.

Le bot nécessite un vrai jeton et une installation sur un serveur pour vérifier les échanges Discord. Les tests locaux et leurs limites figurent dans [le rapport de l’étape 4](RAPPORT_ETAPE_4_DISCORD.md).
