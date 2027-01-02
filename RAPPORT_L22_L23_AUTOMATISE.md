# MAINTiDOC — L2.2 et L2.3, résultats automatisés

## L2.2 — recherche multimodale

CLIP a été restauré dans le cache local à la révision précédemment autorisée. Sur les figures de staging, la sonde réelle donne les rangs suivants.

| Concept | Français | Anglais |
|---|---:|---:|
| Profil locomotive | 2 | 2 |
| Plaques signalétiques | 8 | 10 |

[Sonde CLIP](staging_l2/experiments/visual_l2_01/visual_probe.json). Deux concepts seulement, cibles non validées par un technicien. La recherche lexicale/BGE avec RRF et reranking a aussi été exécutée sur le jeu extractif ci-dessous. La fusion image et texte de bout en bout reste à confirmer sur un jeu photographique indépendant.

| Classement, 20 exercices | nDCG@5 | MRR@10 |
|---|---:|---:|
| RRF lexical/BGE | 0,8562 | 0,8083 |
| Reranker initial | 0,9446 | 0,9250 |
| Reranker adapté | 0,9446 | 0,9250 |

[Mesures](staging_l2/experiments/evaluation_grounded_01.json). Les scores portent sur cinq pages de test et une cible par exercice. L’adaptation n’apporte aucun gain mesuré ici.

## L2.3 — jeu extractif automatique

[800 exercices](staging_l2/experiments/dataset_grounded_01/exercises.jsonl) issus de neuf PDF, avec réponse masquée, extrait source, page, empreinte et partition. Contrôles exécutés sur 800 lignes, 800 questions distinctes, 800 réponses présentes dans les extraits, zéro document partagé entre partitions.

| Partition | Exercices |
|---|---:|
| Entraînement | 723 |
| Validation | 37 |
| Test | 40 |

Les 723 exercices d’entraînement proviennent d’un seul manuel. Les exercices sont générés automatiquement par masquage de mots ou valeurs. La présence de la réponse est contrôlée par construction. La pertinence métier, la diversité sémantique et les jugements de pertinence ne sont pas validés. Aucun exemple n’est déclaré validé humainement. Ce jeu ne satisfait donc pas encore l’exigence de 800 exemples vérifiés au sens d’une validation métier.

## Reproduction

```powershell
.\venv\Scripts\python.exe -B generate_grounded_l2.py
.\venv\Scripts\python.exe -B evaluate_grounded_l2.py
.\venv\Scripts\python.exe -B l2_visual_probe.py --embeddings staging_l2/runs/auto_02/industrial_embeddings/embeddings.json --queries datasets/l2_visual_probe.json --out staging_l2/experiments/visual_l2_01
```

Les modèles doivent être en cache local. Aucune base de production n’a été modifiée.
