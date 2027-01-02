# MAINTiDOC — Intégration du reranker

## Architecture avant et après

| Avant | Après |
|---|---|
| Recherche textuelle ou recherche BGE-M3 / CLIP, fusion RRF, contexte, génération. | Recherche textuelle ou recherche BGE-M3 / CLIP, fusion RRF pour les figures, reranking borné, sélection, contexte, génération. |
| `rerank.py` utilisé par le script d’évaluation. | Le même module est utilisé par `agent.retrieve()` avant le contexte final. |

Le cross-encoder compare la question au contenu textuel de chaque candidat, y compris aux descriptions des figures. Il ne compare pas directement les scores BGE et CLIP et n’analyse pas les pixels des figures.

## Parcours et repli

1. `agent.py` choisit la recherche textuelle, multimodale ou agentique.
2. La recherche de figures conserve la fusion RRF et la déduplication existantes.
3. `retrieve()` transmet les candidats à `rerank_with_fallback()` dans `rerank.py`.
4. Le cross-encoder réordonne au plus le nombre configuré de candidats. Le reste éventuel garde son ordre initial. La sélection finale conserve les limites de recherche directe de quatre figures par défaut et six passages.
5. Les nœuds et leurs scores d’origine sont conservés. Les citations, pages, versions et chemins restent disponibles pour le contexte et la réponse Pydantic.

Les outils de l’agent fournissent leurs résultats initiaux pendant la sélection d’outils. Le reranking intervient avant le contexte de la réponse finale. Si le modèle manque, échoue ou renvoie des scores invalides, l’ordre initial est conservé et un avertissement est journalisé. Un échec de chargement est mémorisé jusqu’au redémarrage du processus.

## Configuration

| Variable | Défaut | Effet |
|---|---|---|
| `RERANK_ENABLED` | `1` | Active le reranking applicatif. `0` conserve le classement initial. |
| `RERANK_CANDIDATES` | `12` | Nombre maximal de candidats soumis au cross-encoder. |
| `RERANK_BATCH_SIZE` | `8` | Taille des lots de prédiction. |
| `RERANK_MODEL` | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` | Modèle local du cross-encoder. |

Le chargement est différé, partagé dans le processus et limité aux fichiers locaux. Aucun téléchargement automatique n’est demandé. Les paramètres numériques doivent être des entiers positifs. Le modèle doit être présent dans le cache local ou désigné par un chemin local.

## Fichiers modifiés

| Fichier | Modification |
|---|---|
| `agent.py` | Raccordement après récupération et fusion, sélection finale. |
| `rerank.py` | Chargement local différé, cache, limite de candidats et repli. |
| `test_rerank_integration.py` | Tests du reranking, du parcours et des citations. |
| `test_multimodal_integration.py` | Restauration ciblée des modules simulés pour éviter de décharger NumPy entre tests. |
| `RAPPORT_INTEGRATION_RERANKER.md` | Présent rapport. |

Les modules d’ingestion, de maintenance, MCP et workflow ainsi que les index restent inchangés.

## Tests exécutés

| Vérification | Résultat |
|---|---|
| Suite hors ligne avec modèles et services simulés | 18 tests réussis. Ordre, métadonnées, citations, activation, erreurs, liste vide, limite et raccordement RRF couverts. |
| Parcours `retrieve()` simulé | Recherche BGE/CLIP, RRF puis reranking vérifiés avec candidats contrôlés. |
| Reranker réel en cache local | Chargement et prédiction réussis hors ligne sur trois passages français. Ordre obtenu `[1, 0, 2]` pour la question sur le débit de la pompe P-200. Réutilisation du modèle confirmée. |
| Application complète | Non vérifiée avec PGVector et Ollama réels. |

Commande de reproduction des tests simulés depuis la racine sous PowerShell.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.\venv\Scripts\python.exe -B -m unittest -v test_rerank_integration test_multimodal_search test_multimodal_integration
```

Le premier essai de suite a exposé une restauration trop large de `sys.modules` et deux défauts de raccordement des tests/configurations. Ils ont été corrigés avant la suite finale réussie.

## Limites

L’essai réel couvre un seul exemple contrôlé. Il ne mesure pas la qualité sur le corpus, le gain nDCG/MRR, la latence en production ou la pertinence des citations générées. Les tests de non-régression des services réels restent à effectuer. L’incertitude conserve les scores BGE d’origine et ses seuils existants. Les résultats uniquement CLIP n’ont pas de score BGE.

Aucun index ni donnée n’a été supprimé. Aucun entraînement ni téléchargement de modèle n’a été effectué. La phase suivante n’est pas engagée.
