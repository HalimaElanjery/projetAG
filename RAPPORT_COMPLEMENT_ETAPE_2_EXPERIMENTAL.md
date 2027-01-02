# Étape 2 — complément expérimental

## Comparaison des classements

Résultats réels sur huit questions du manuel de développement déjà utilisé pour régler le vocabulaire. Même top 10 hybride pour les trois configurations, textes des pages entières pour le reranking. Une page pertinente par question.

| Configuration | nDCG@5 | MRR@10 |
|---|---:|---:|
| Sans reranker | 0,1734 | 0,1960 |
| Reranker initial | 0,6250 | 0,6250 |
| Tête adaptée | 0,6250 | 0,6250 |

Les deux rerankers obtiennent les mêmes scores agrégés. Le modèle adapté a été entraîné sur 44 pseudo-labels, sans contrôle humain. Le manuel de développement diffère des manuels d’entraînement, mais son vocabulaire a déjà servi au réglage. Ces mesures ne démontrent pas un gain de généralisation. Le top 10 et les pages entières expliquent que les résultats puissent différer de l’ancien essai sur passages et top 12.

Preuves [mesures détaillées](staging_l2/experiments/comparaison_reranker_01.json), [entraînement](staging_l2/experiments/reranker_auto_01/experiment.json).

## Parcours multimodal

62 tests unitaires ciblés réussis sur photo, API photo, recherche multimodale et reranking. Plusieurs appels sont simulés. Des avertissements signalent notamment l’absence de `common.encode_photo` dans un chemin testé ; les tests réussis ne garantissent pas une recherche photo réelle. Le contrôle réel de photographie via Ollama reste non vérifié dans cette session, son port étant inaccessible.

Le lancement incluant `test_structured.py` a échoué à l’import sur une connexion PostgreSQL refusée à localhost:5432. Aucune base n’a été démarrée ni modifiée volontairement.

## État restant

- L2.1 et L2.6 restent partiels, faute de nouveau parcours photo réel vérifié dans cette session.
- L2.2 est démontré sur le jeu de développement limité, avec des réserves sur la recherche photo.
- L2.3 reste partiel, 800 paires générées, 67 questions et 44 pseudo-labels retenus.
- L2.4 possède un modèle adapté expérimental enregistré et rechargé.
- L2.5 dispose de la comparaison ci-dessus. Une évaluation indépendante représentative reste nécessaire.

## Reproduction

`python -B compare_l2_experimental.py` réutilise les sorties de développement locales et les modèles en cache. Les sorties existantes sont protégées contre les écrasements différents.

`python -B -m unittest -q test_photo_analysis test_photo_api test_multimodal_search test_rerank_integration`
