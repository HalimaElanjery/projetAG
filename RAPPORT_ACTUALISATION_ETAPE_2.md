# Étape 2 — résultats complémentaires

## Bilan

| Livrable | Résultat |
|---|---|
| L2.1 VLM | Inférence réelle réussie sur Warman après un premier échec. Deux observations, famille pompe, incertitude vraie. Exactitude métier non certifiée. |
| L2.2 RAG multimodal | RRF et reranking testés. Comparaison sur huit questions de développement. Recherche photo réelle de bout en bout non vérifiée ici. |
| L2.3 Dataset | 800 paires, 67 questions et 12 pages. 44 pseudo-labels retenus, 756 abstentions. Exigence de 800 exemples vérifiés non satisfaite. |
| L2.4 Adaptation | Tête du reranker entraînée sur CPU, sauvegardée et rechargée. Modèle expérimental en staging. |
| L2.5 Métriques | Comparaison réalisée sur huit questions de développement, sans validation indépendante finale. |
| L2.6 Application | 62 tests ciblés réussis, principalement simulés. Parcours complet photo et recherche avec base réelle non vérifié. |

## Essai photo réel

`observe_photo()` avec `qwen3-vl:2b-instruct` et `data/Warman_centrifugal_pump.jpg` a retourné

- « la pompe est de couleur blanche avec des traces de rouille et de saleté »
- « un élément de la pompe est en forme de triangle avec des trous de fixation »

Famille `pompe`, `uncertain=true`. Ces descriptions sont les sorties du modèle. Leur exactitude visuelle n’a pas été certifiée. Le premier essai automatisé a échoué après 109,4 s, comme consigné dans [son rapport](staging_l2/runs/phase2_photo_final_01/vlm.json). L’appel suivant a réussi. La stabilité n’est pas démontrée.

## Métriques

| Configuration | nDCG@5 | MRR@10 |
|---|---:|---:|
| Sans reranker | 0,1734 | 0,1960 |
| Initial | 0,6250 | 0,6250 |
| Adapté | 0,6250 | 0,6250 |

[Mesures](staging_l2/experiments/comparaison_reranker_01.json). Le manuel a déjà servi au réglage du vocabulaire. Aucun gain du modèle adapté n’est démontré.

## Tests et limites

`python -B -m unittest -q test_photo_analysis test_photo_api test_multimodal_search test_rerank_integration` a réussi, 62 tests. Un essai supplémentaire incluant `test_structured` a échoué à l’import sur PostgreSQL localhost:5432 indisponible. Les avertissements `common.encode_photo` observés dans les tests concernent notamment des modules simulés. La fonction existe dans le module réel.

Aucune migration ni modification de production. Les points encore ouverts sont la diversité du dataset, les jugements indépendants, la stabilité du VLM et une recette photo avec les services documentaires réels.
