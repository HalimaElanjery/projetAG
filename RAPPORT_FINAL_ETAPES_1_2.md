# MAINTiDOC — bilan des étapes 1 et 2

> [Continuation des étapes 1 et 2](RAPPORT_CONTINUATION_ETAPES_1_2.md) — contrôles d’accès réels, OCR mixte, tableaux, figures et comparaison bilingue. Barème inchangé.

> Complément de réalisation disponible dans [RAPPORT_COMPLEMENT_PROGRESS_ETAPES_1_2.md](RAPPORT_COMPLEMENT_PROGRESS_ETAPES_1_2.md). L’OCR intégré fonctionne sur les pages de test, le parcours réel a été vérifié sur PGVector de staging et la production était arrêtée. Les statuts restent à 66,7 % et 50 % selon le barème précédent.

## Verdict

Le parcours documentaire fonctionne sur les cas réels testés. La validation complète des étapes 1 et 2 reste partielle. Aucun entraînement, aucune migration et aucune réindexation de production n’ont été effectués. Les modifications locales préexistantes ont été conservées.

- [Rapport détaillé étape 1](RAPPORT_ETAPE_1_AUTOMATISATION.md)
- [Rapport détaillé étape 2](RAPPORT_ETAPE_2_AUTOMATISATION.md)
- [Bilan orchestré et empreintes](staging_l2/full/bilan_cloture/bilan.md)

## Checklist et progression

| Étape | Critère vérifié | Statut |
|---|---|---|
| L1.1 | Architecture et documentation du socle | DONE |
| L1.2 | Ingestion avec provenance, OCR et tableaux réels | PARTIAL |
| L1.3 | Index persistant, métadonnées et conformité au moteur demandé | PARTIAL |
| L1.4 | Réponses fondées, citations et abstention | PARTIAL |
| L1.5 | Parcours Streamlit question/réponse et citations dans AppTest | DONE |
| L1.6 | Tests et cloisonnement documentaire complet | PARTIAL |
| L2.1 | Analyse photographique exploitable et vérification technique | PARTIAL |
| L2.2 | Extraction et provenance des figures industrielles | PARTIAL |
| L2.3 | Embeddings et recherches texte/image vérifiés sur corpus représentatif | PARTIAL |
| L2.4 | Fusion et reranking évalués indépendamment | PARTIAL |
| L2.5 | Annotations, données indépendantes et adaptation du reranker | PARTIAL |
| L2.6 | Application multimodale validée sur cas industriels | PARTIAL |

Barème indicatif par livrable, à poids égal, fondé sur les critères ci-dessus. DONE vaut 1, PARTIAL 0,5, BLOCKED et NOT_STARTED 0. Étape 1, 4/6 soit 66,7 %. Étape 2, 3/6 soit 50 %. Ce barème conservateur mesure les livrables complets et n’est pas directement comparable aux anciennes estimations. Les sous-tâches bloquées comprennent l’OCR réel sans Tesseract, les partitions indépendantes et le fine-tuning sans données validées ni autorisation.

## Exécution et résultats

Les [tests finaux](staging_l2/runs/global_01/tests_final/global_tests.json) ont réussi, avec 150 tests unitaires, 18 MCP et 26 workflow, ainsi que pip check et contrôles complémentaires. Les suites comportent des simulations. Les [contrôles d’accès et de structure](staging_l2/runs/global_01/readonly_final/readonly.json) ont aussi été exécutés avec services réels et PostgreSQL en lecture seule. Les [appels API et AppTest](staging_l2/runs/global_01/live_final/live.json) utilisent les services réels avec un adaptateur ASGI pour Streamlit. Le navigateur interactif n’a pas été testé.

Une erreur native Ollama avait été observée lorsque le reranker partageait le processus avec le reste de l’application. Le reranking est désormais isolé par défaut. Les scénarios finaux P-200 et C-310 réussissent, sans démontrer à eux seuls la cause interne du crash ni la stabilité sur toutes les machines.

Les [244 annotations automatiques](staging_l2/runs/global_01/annotation_quality/annotation_metrics.json) sont des propositions non calibrées. Aucun humain ne les a validées. Le contrôle interdit l’entraînement avec ces données. Les essais VLM historiques ne garantissent pas leur exactitude technique.

## Reproduire

Depuis PowerShell, avec les modèles déjà présents localement

```powershell
Set-Location D:\projetAG
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
.\venv\Scripts\python.exe -B maintidoc_full.py --run-id verification_01 --reuse-multimodal auto_02 --live --readonly-checks
```

Choisir un identifiant neuf pour une nouvelle expérience. Relancer avec le même identifiant et la même configuration reprend les checkpoints compatibles. Les options live et readonly utilisent les services locaux et peuvent durer plusieurs minutes. Les modèles ne sont pas téléchargés. Pour agréger seulement les résultats historiques disponibles

```powershell
.\venv\Scripts\python.exe -B maintidoc_full.py --run-id bilan_verifie --existing-global global_01 --reuse-multimodal auto_02
```

## Modifications et limites

Les corrections ciblées concernent agent.py, common.py, model_worker.py et rerank.py, avec des adaptations de test_rerank_integration.py et test_structured.py. Les nouveaux scripts l1_*, l2_annotation_*, maintidoc_pipeline.py et maintidoc_full.py automatisent les mesures et les exports de staging. Les modifications antérieures du dépôt sont conservées. Les résultats détaillés, journaux et checkpoints restent dans staging_l2.

Actions restantes avec intervention externe

1. Autoriser l’installation de Tesseract et des langues puis tester un PDF scanné réel.
2. Décider du traitement des métadonnées d’accès historiques avant toute écriture en production.
3. Faire valider les annotations par des techniciens et fournir des documents indépendants supplémentaires.
4. Autoriser séparément le fine-tuning lorsque les prérequis sont satisfaits et comparer les trois configurations sur un test indépendant.
5. Décider séparément de la conformité Qdrant si ce moteur reste exigé.
