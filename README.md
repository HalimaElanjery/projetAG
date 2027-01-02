# MAINTiDOC

Assistant documentaire multimodal et agentique pour les techniciens de maintenance.

## Réalisations des quatre étapes

| Étape | Réalisations | Limites et preuves |
|---|---|---|
| 1 — RAG documentaire | Extraction PDF, OCR local, métadonnées, BGE-M3, recherche PGVector, API FastAPI et interface Streamlit. Réponses sourcées sur P-200 et C-310, abstention testée. | PGVector remplace Qdrant demandé dans la feuille de route. Droits historiques et OCR industriel à compléter. [Rapport étape 1](RAPPORT_FINAL_ETAPES_1_2.md) |
| 2 — Multimodalité et fine-tuning | Extraction de figures, CLIP, fusion RRF, reranking, VLM Qwen3-VL, sorties Pydantic et parcours photo. Génération de 800 exercices extractifs et adaptation expérimentale du reranker sur 44 pseudo-labels. | 800 exercices issus de 9 PDF, dont 723 du même manuel. Aucune validation métier. Comparaison expérimentale disponible, sans gain mesuré du modèle adapté. [Résultats L2.2/L2.3](RAPPORT_L22_L23_AUTOMATISE.md) · [Bilan](RAPPORT_ACTUALISATION_ETAPE_2.md) |
| 3 — Agentique et MCP | Workflow LangGraph persistant, serveur et client MCP, consultation d’historique et de tickets, brouillon, approbation explicite liée au contenu et contrôle des droits. | Validation locale sur maintenance simulée. Connecteur industriel et fournisseur d’identité externe à raccorder. [Rapport étape 3](RAPPORT_ETAPE_3.md) |
| 4 — Discord et déploiement | Bot discord.py, huit commandes, association des identités côté serveur, Docker Compose, tests du pont et 150 scénarios simulés. | Connexion Discord réelle et déploiement Compose complet à valider. [Guide Discord](GUIDE_DISCORD.md) · [Rapport étape 4](RAPPORT_ETAPE_4_DISCORD.md) |

### Résultats expérimentaux de l’étape 2

| Configuration | nDCG@5 | MRR@10 |
|---|---:|---:|
| RRF lexical/BGE | 0,8562 | 0,8083 |
| Reranker initial | 0,9446 | 0,9250 |
| Reranker adapté | 0,9446 | 0,9250 |

Mesures sur 20 exercices extractifs et cinq pages de test. La qualité métier n’est pas certifiée. Le modèle adapté reste en staging et n’est pas activé en production. [Mesures détaillées](staging_l2/experiments/evaluation_grounded_01.json) · [Manifeste d’entraînement](staging_l2/experiments/reranker_auto_01/experiment.json)

### Démonstration

1. Démarrer PostgreSQL/PGVector, Ollama, FastAPI et Streamlit selon les commandes ci-dessous.
2. Poser « Quel est le débit nominal de la pompe P-200 ? » et vérifier la citation.
3. Envoyer une photographie dans **Questions**, puis consulter les observations, sources et incertitudes.
4. Préparer un ticket avec une identité autorisée, examiner le brouillon et choisir approbation ou annulation.
5. Pour Discord, suivre le [guide d’installation](GUIDE_DISCORD.md). Ne jamais publier les jetons ou fichiers secrets.

L’onglet **Validation étape 2** présente les résultats du dataset et des métriques et permet des essais photo. Les essais lourds sont réservés à une identité responsable.

Le bot Discord, sa configuration et son déploiement sont décrits dans [GUIDE_DISCORD.md](GUIDE_DISCORD.md). Les mesures figurent dans [RAPPORT_ETAPE_4_DISCORD.md](RAPPORT_ETAPE_4_DISCORD.md).

Assistant documentaire de maintenance avec recherche textuelle et multimodale. Le socle utilise PostgreSQL avec pgvector, LlamaIndex, BGE-M3, LangChain, Ollama, FastAPI et Streamlit.

## Architecture

| Composant | Fonction |
|---|---|
| `ingest.py` / `ingest_all.py` | Lecture PDF PyMuPDF/LlamaIndex, découpage, métadonnées, tableaux et figures. OCR local facultatif sur les pages scannées. |
| `common.py` | BGE-M3 (1 024 dimensions), CLIP (512), deux tables PGVector. |
| `agent.py` | Recherche, fusion RRF des figures, reranking, contexte documentaire, génération Ollama et citations Pydantic. |
| `api.py` | FastAPI avec `/health`, `/ask`, `/ask-photo`, `/image` et les routes authentifiées `/agent/requests`. |
| `app.py` | Streamlit pour les questions, photos, références et workflow de tickets. |
| `workflow.py`, `mcp_*.py`, `maintenance_core.py` | Préparation et approbation des tickets, échanges MCP et données de maintenance. |

Le texte est découpé par page avec une taille cible de 512 jetons et un chevauchement de 64. Les nouveaux passages portent le document, la page, la version, la famille et le niveau documentaire. Certaines lignes historiques ont des métadonnées incomplètes.

La feuille de route demande Qdrant. Ce dépôt utilise PGVector. Aucun changement de moteur n’est automatique. Une éventuelle migration demanderait un nouvel index, la conservation des métadonnées et la comparaison des résultats avant bascule.

## Prérequis et lancement

Python 3.13, PostgreSQL avec pgvector ou Docker Compose, Ollama et modèles locaux préalablement disponibles sont nécessaires. Les modèles BGE et CLIP sont chargés depuis le cache local. Le LLM par défaut est `llama3.2:3b` et le VLM `qwen3-vl:2b-instruct`. Pour ce dernier, le contexte par défaut est de 4096 jetons et le calcul CPU est privilégié avec `num_gpu=0`.

Depuis `D:\projetAG`, avec l’environnement Python préparé, les dépendances de `requirements.txt` et Ollama déjà disponibles. Démarrer la base :

```powershell
docker compose up -d db
```

Dans un premier terminal, démarrer l’API :

```powershell
.\venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Dans un second terminal, démarrer Streamlit :

```powershell
$env:MAINTIDOC_API_URL = "http://127.0.0.1:8000"
.\venv\Scripts\python.exe -m streamlit run app.py
```

Le parcours texte fonctionne dans Streamlit; l’API doit aussi être lancée pour les photos et les tickets. Les routes agentiques exigent `MAINT_API_TOKENS`, un objet JSON qui associe des jetons Bearer d’au moins 32 caractères aux identités de maintenance connues. Le rôle transmis au RAG ne peut pas dépasser le rôle issu du jeton. Vérifier l’API avec `Invoke-RestMethod http://127.0.0.1:8000/health`.

`GET /health` indique que l’application répond. `POST /ask` reçoit une question et renvoie une réponse structurée avec citations, pages et incertitude. La documentation interactive est disponible à `http://127.0.0.1:8000/docs` lorsque l’API est lancée.

## Ingestion documentaire

```powershell
.\venv\Scripts\python.exe ingest.py "data/docs/manuel_pompe_p200.pdf" --version 1.0 --family pompe --access public
```

L’ingestion écrit des passages dans la base et peut produire des images et des descriptions locales. Une version déjà présente sous le même nom est ignorée. Une nouvelle version est ajoutée sans supprimer l’ancienne. Les lignes historiques sans version sont considérées comme version `1.0` pour cette détection. L’ingestion simultanée du même document par plusieurs processus n’est pas coordonnée.

`ingest_all.py` lit `data/docs/catalog.json`. Il peut être lancé après vérification des documents à indexer. Ne lancez pas d’ingestion pour une simple consultation de l’index.

Pour les pages sans texte contenant des images, PyMuPDF tente l’OCR local si `OCR_ENABLED=1` (défaut). Tesseract et ses données linguistiques doivent être disponibles localement. `OCR_LANGUAGE` vaut `eng` par défaut ; utiliser `fra+eng` si les données correspondantes sont installées. Si l’OCR échoue, la page est signalée et son texte n’est pas indexé.

## Configuration et tests

| Variable | Usage |
|---|---|
| `LLM_MODEL`, `VLM_MODEL` | Modèles Ollama de génération et de vision. |
| `VLM_TEMPERATURE`, `VLM_NUM_PREDICT`, `VLM_TIMEOUT` | Options et délai du VLM; valeurs Moondream par défaut : 0, 150 et 120 secondes. |
| `PGHOST`, `PGPORT`, `PGUSER`, `PGPASSWORD`, `PGDATABASE` | Connexion PostgreSQL; valeurs locales de démonstration conservées comme défauts. |
| `USE_CLIP`, `CLIP_TEXT_MULTILINGUAL` | Branches de recherche visuelle. |
| `RERANK_ENABLED`, `RERANK_CANDIDATES`, `RERANK_MODEL` | Activation, taille du pool et modèle local de reranking. |
| `OCR_ENABLED`, `OCR_LANGUAGE` | OCR local facultatif. |

Tests fonctionnels hors ligne :

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.\venv\Scripts\python.exe -B -m unittest -v test_document_text test_photo_analysis test_photo_api test_rerank_integration test_multimodal_search test_multimodal_integration test_l2_pipeline test_validation_l1_4
```

Ces tests utilisent des images et PDF en mémoire ainsi que des services simulés. Ils ne valident pas la qualité des réponses en production. `RAPPORT_TESTS_FINAL.md` sépare les résultats historiques des tests bloqués dans la session actuelle. Les rapports de phases et `RAPPORT_FINAL_ETAPE_1.md` précisent les vérifications effectuées et les limites.

## Démonstration avec photographie

Avec PostgreSQL et Ollama déjà démarrés, lancer l’API puis Streamlit dans deux terminaux.

```powershell
.\venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

```powershell
$env:MAINTIDOC_API_URL = "http://127.0.0.1:8000"
.\venv\Scripts\python.exe -m streamlit run app.py
```

Dans l’onglet Questions, ouvrir « Question avec une photographie », choisir une image et saisir une question. L’API `POST /ask-photo` transmet l’image décodée à `agent.ask_photo()`. Si l’analyse automatique échoue ou ne fournit pas d’observations utiles, une description manuelle peut être saisie. La description manuelle contourne le VLM, est signalée comme non vérifiée et sert à lancer la recherche documentaire sans filtre d’équipement. Les questions textuelles continuent à utiliser le parcours existant.

Le VLM Ollama configuré par `VLM_MODEL` doit être disponible localement. Sans lui, le parcours demande une précision, sauf si le technicien fournit une description manuelle. La recherche par description manuelle est fonctionnelle dans le code, mais les nouveaux tests de raccordement n’ont pas été exécutés dans cette session. Voir `GUIDE_DEMONSTRATION.md` pour les essais et limites.

## Étape 2 : données, entraînement et mesure

Les recherches textuelles utilisent BGE-M3, les figures utilisent l’encodeur CLIP disponible localement, et les rangs sont fusionnés par RRF avant le cross-encoder existant. Le modèle multilingue CLIP n’est pas disponible dans le cache lors du dernier essai : l’encodeur CLIP standard a servi et sa dimension observée était 512. Cela ne démontre pas la qualité du texte français dans cet espace.

Pour préparer des candidats annotés à partir des PDF et jeux déjà présents, exécuter :

```powershell
.\venv\Scripts\python.exe -B prepare_l2_dataset.py --out datasets/l2_a_valider_2027-01-01.jsonl
```

Le fichier courant `datasets/l2_a_valider.jsonl` contient les questions et passages candidats, avec versions/familles issues du catalogue. Tous les exemples sont `pending`, les niveaux de pertinence sont vides, et les références historiques sont des suggestions. Le script exclut les questions dont la seule référence est `testMain.pdf`. Il ne crée donc pas un dataset validé. Les annotations doivent être relues, réparties par groupes entre train/validation/test, et signées par un identifiant de relecteur et une date avant l’entraînement. Les sorties sont créées sans écrasement. Choisir un nouveau nom pour chaque préparation.

Une fois au moins 800 questions réellement relues, avec les trois splits et au moins un candidat positif et négatif par question, l’entraînement hors ligne peut être demandé :

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
.\venv\Scripts\python.exe -B train_l2_reranker.py --data datasets/l2_verifie.jsonl --output models/l2_reranker_v1 --epochs 1 --batch-size 2
```

Le script refuse les candidats non vérifiés et un dossier de sortie déjà existant. L’évaluation réelle documentée utilise présentement les annotations historiques, dont la provenance n’est pas démontrée :

```powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:PGOPTIONS = "-c default_transaction_read_only=on"
.\venv\Scripts\python.exe -B eval_l2_comparison.py --data eval_set_hard.json --legacy --out resultats_l2_reference_2027-01-01.json
```

Le rapport garde le même pool de candidats par question pour comparer sans reranker et avec reranker initial. Ajouter `--adapted models/l2_reranker_v1` uniquement après un entraînement validé. Les 30 questions difficiles donnent actuellement nDCG@5 0,9464 sans reranker et 0,8841 avec le reranker initial, MRR@10 0,9278 et 0,8603 respectivement. Ces résultats reprennent des annotations historiques, pas un jeu indépendant dont la vérification est prouvée. Ils ne constituent pas une comparaison complète des trois configurations.

Le contrôle de `POST /ask-photo` limite la taille à 10 Mio par défaut, vérifie extension, MIME, signature/décodage et limite de pixels (20 millions par défaut). Les limites se règlent avec `PHOTO_MAX_BYTES` et `PHOTO_MAX_PIXELS`. Les données sont passées en mémoire au parcours photo existant.

Voir [RAPPORT_ETAPE_2.md](RAPPORT_ETAPE_2.md) pour les statuts et preuves L2.1 à L2.6.

## État avant soutenance

La validation locale a réussi sur 56 tests fonctionnels. PostgreSQL a fourni 43 passages et 5 images. L’API a répondu à une question réelle sur C-310 avec une citation page 1. Les consultations MCP et le démarrage Streamlit ont également répondu.

Les essais réels de Moondream 1.8B et Qwen3-VL 2B ont produit des observations vides sur les images rapportées. Le secours par description manuelle a été ajouté, mais reste à valider avec les tests. Les rôles de l’API/Streamlit sont des identités de démonstration et ne remplacent pas une authentification de production.

Les commandes PowerShell complètes, le parcours conseillé et les limites figurent dans [GUIDE_DEMONSTRATION.md](GUIDE_DEMONSTRATION.md).

Le workflow d’approbation utilise un checkpointer SQLite local (`MAINT_WORKFLOW_DB_PATH`, par défaut `data/maintenance_workflow.sqlite`) afin de reprendre une demande après redémarrage de l’API. Protéger ce fichier comme les données de maintenance : il contient les états et brouillons des demandes.
