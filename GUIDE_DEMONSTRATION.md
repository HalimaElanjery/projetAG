# MAINTiDOC — Guide de démonstration

## Automatisation L2 en staging

Les commandes suivantes utilisent les modèles déjà présents. Choisir un identifiant inédit pour chaque nouvel essai. Le téléchargement facultatif concerne uniquement les petits PDF admis par le contrôle des droits. L’inférence VLM facultative peut prendre plusieurs minutes.

~~~powershell
Set-Location D:\projetAG
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:PGOPTIONS = "-c default_transaction_read_only=on"
$env:OMP_NUM_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
.\venv\Scripts\python.exe -B l2_automation.py --run-id demo_01 --download --real-vlm
~~~

Relancer exactement la même commande reprend les étapes dont les checkpoints et empreintes sont intacts. Après changement de code ou d’entrées, utiliser un nouvel identifiant. Omettre `--download` et `--real-vlm` pour éviter le téléchargement et l’inférence. Sans téléchargement, les sondages industriels peuvent être bloqués. Les sorties sont sous `staging_l2/runs/demo_01/`.

Le pipeline ne lance pas de fine-tuning. Le contrôle des données et les sondages sont décrits dans [le rapport d’automatisation](RAPPORT_AUTOMATISATION_ETAPE_2.md). Les métriques des schémas synthétiques ne mesurent pas la qualité industrielle.

## Validation complémentaire de l’étape 2

La comparaison textuelle historique est reproductible avec les commandes ci-dessous. Choisir un nom de sortie inexistant pour chaque mesure. Les modèles doivent être déjà disponibles localement.

~~~powershell
Set-Location D:\projetAG
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
$env:PGOPTIONS = "-c default_transaction_read_only=on"
$env:MAINTIDOC_LOW_MEMORY = "0"
.\venv\Scripts\python.exe -B eval_l2_comparison.py --data eval_set_hard.json --legacy --mode text --out mesure_texte_nouvelle.json
$env:MAINTIDOC_LOW_MEMORY = "1"
~~~

Pour un jeu relu et séparé, remplacer le fichier par le JSONL validé et retirer `--legacy`. Les modes `visual` et `combined` évaluent respectivement le texte vers les figures CLIP et la fusion avec la recherche textuelle. Ajouter `--adapted chemin_du_modele_local` uniquement après un entraînement validé. Les figures sans métadonnée d’accès sont exclues.

Les annotations graduées utilisent `relevance_grade` 0, 1 ou 2 pour chaque candidat, et `relevance` 0 pour le grade 0, 1 pour les grades 1 et 2. Renseigner le relecteur, la date, les passages attendus et le split après vérification humaine. Aucun entraînement ne doit partir des 61 propositions en attente.

Une photo uniforme donne une observation vide. Les descriptions sont indicatives. Sur la machine de test, une erreur Ollama `std::bad_alloc` a été observée ; réessayer sans autres modèles chargés et utiliser la description manuelle si nécessaire.

## Recherche multimodale — limites de la démonstration

Le test réel de Warman a retourné des observations avec une incertitude élevée et aucune citation documentaire. Indiquer « La référence exacte est inconnue » pour permettre la description prudente si aucun manuel compatible n’est disponible. Les observations restent à vérifier. Les figures existantes de testMain.pdf ne sont pas des figures industrielles et ne disposent pas de niveau d’accès explicite. Elles ne sont pas accessibles via le nouvel accès sécurisé.

Pour reproduire la comparaison historique avec les modèles déjà en cache et PostgreSQL disponible, choisir un nom de sortie inexistant.

~~~powershell
Set-Location D:\projetAG
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:MAINTIDOC_LOW_MEMORY = "0"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
.\venv\Scripts\python.exe -B eval_l2_comparison.py --data eval_set_hard.json --legacy --out resultats_l2_nouvelle_mesure.json
$env:MAINTIDOC_LOW_MEMORY = "1"
~~~

Les 30 annotations historiques restent à confirmer. La configuration adaptée n’a pas été entraînée. Une évaluation sur des manuels industriels exige des figures autorisées et des annotations indépendantes.

## Préparation

Utiliser PowerShell dans D:\projetAG. PostgreSQL/PGVector et Ollama doivent déjà être disponibles. Vérifier les services sans réindexer les documents.

~~~powershell
Set-Location D:\projetAG
Invoke-RestMethod http://127.0.0.1:11434/api/version
(Invoke-RestMethod http://127.0.0.1:11434/api/tags).models | Select-Object name
~~~

Si PostgreSQL est arrêté, démarrer uniquement son service existant avec docker compose up -d db. Le volume existant doit être conservé. Ne pas lancer d’ingestion pendant la démonstration.

## Terminal API

~~~powershell
Set-Location D:\projetAG
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:MAINTIDOC_LOW_MEMORY = "1"
$env:MAINTIDOC_MODEL_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
$env:VLM_MODEL = "qwen3-vl:2b-instruct"
$env:VLM_KEEP_ALIVE = "0"
$env:LLM_KEEP_ALIVE = "0"
.\venv\Scripts\python.exe -B -m uvicorn api:app --host 127.0.0.1 --port 8000
~~~

Les modèles doivent être présents localement. BGE-M3 est résolu dans venv/model-cache et CLIP et le reranker peuvent être résolus dans le cache Hugging Face local de l’utilisateur. Le mode mémoire réduite isole les requêtes BGE dans un processus court. Il privilégie la stabilité et augmente la latence. Une seule requête BGE s’exécute à la fois.

## Terminal Streamlit

~~~powershell
Set-Location D:\projetAG
$env:MAINTIDOC_API_URL = "http://127.0.0.1:8000"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
.\venv\Scripts\python.exe -B -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
~~~

Ouvrir http://127.0.0.1:8501. Vérifier l’API avec Invoke-RestMethod http://127.0.0.1:8000/health.

## Parcours conseillé

1. Sélectionner le rôle public. Poser « Quelle est la pression de fonctionnement du compresseur C-310 ? ». Vérifier 8 bar, le manuel et la page 1.
2. Poser une question sans réponse dans les documents. Montrer l’incertitude et l’absence de citation si aucune preuve ne suffit.
3. Charger data/Warman_centrifugal_pump.jpg dans l’onglet photo. Indiquer que la référence est inconnue. Le VLM peut prendre environ deux minutes sur CPU. Présenter les observations comme non confirmées. Les figures indexées sont académiques et ne permettent pas d’identifier le modèle de pompe.
4. Si le VLM échoue, saisir une description manuelle des éléments visibles et expliquer qu’elle vient de l’utilisateur. L’application peut s’abstenir de citer en l’absence de manuel compatible.
5. Présenter le brouillon de ticket et l’approbation humaine uniquement si l’identité de maintenance est configurée. Utiliser le simulateur local et suivre la procédure ci-dessous.

## Tickets locaux authentifiés

Dans le terminal API, avant son démarrage, générer un jeton aléatoire de démonstration et le transmettre au terminal Streamlit. Ne pas publier ce jeton ni le commiter.

~~~powershell
$tokenBytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$rng.GetBytes($tokenBytes)
$rng.Dispose()
$ticketToken = ([BitConverter]::ToString($tokenBytes)).Replace("-", "").ToLowerInvariant()
$tokenMap = @{}
$tokenMap[$ticketToken] = "alice"
$env:MAINT_API_TOKENS = ConvertTo-Json -Compress -InputObject $tokenMap
$env:MAINT_EQUIPMENT_ACCESS = '{"alice":["P-200","C-310"]}'
$env:MAINT_WORKFLOW_DB_PATH = "data/maintenance_workflow.sqlite"
$env:MAINT_BACKEND = "simulated"
$ticketToken
~~~

Lancer ensuite l’API. Dans le terminal Streamlit, définir MAINTIDOC_TICKET_TOKEN avec ce jeton ou le saisir dans le champ protégé. Choisir le rôle technicien. Préparer un brouillon pour P-200 et vérifier son contenu avant toute approbation. La création exige une décision explicite et une empreinte correspondante. Le stockage de démonstration est distinct de PGVector.

## Vérifications reproductibles

~~~powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:MAINTIDOC_MODEL_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
.\venv\Scripts\python.exe -B -m unittest -q test_model_paths test_model_worker test_pdf_figures test_photo_ui test_photo_api test_photo_analysis test_l2_pipeline test_rerank_integration test_multimodal_search test_multimodal_integration test_validation_l1_4 test_document_text test_agent_api test_agent_restart test_ticket_ui test_mcp_client_unit test_enterprise_adapters
.\venv\Scripts\python.exe -B test_mcp.py
.\venv\Scripts\python.exe -B test_workflow.py
.\venv\Scripts\python.exe -B -m pip check
~~~

Évaluation réelle sur les annotations historiques, avec un nouveau nom de sortie et PostgreSQL en lecture seule

~~~powershell
$env:PGOPTIONS = "-c default_transaction_read_only=on"
.\venv\Scripts\python.exe -B eval_l2_comparison.py --data eval_set_hard.json --legacy --out resultats_l2_reproduction.json
Remove-Item Env:PGOPTIONS
~~~

Les annotations historiques ne constituent pas un jeu indépendant vérifié. Aucun modèle adapté n’est disponible. Pour examiner les anciens vecteurs sans écrire, lancer repair_text_embeddings.py sans --apply. La sauvegarde de la réparation précédente se trouve dans venv/embedding-backups.

Si Ollama renvoie une erreur CPU_REPACK ou Windows 1455, vérifier la mémoire virtuelle et fermer les applications inutiles. Aucun changement système automatique n’est effectué.

