# Étape 2 — multimodalité et préparation du reranking

> État historique ci-dessous. Le [complément de réalisation](RAPPORT_COMPLEMENT_PROGRESS_ETAPES_1_2.md) présente la sonde CLIP, l’essai Qwen et les annotations actualisées.

Les résultats multimodaux réutilisés proviennent de [auto_02](staging_l2/runs/auto_02/pipeline.json). Les empreintes des sorties ont été contrôlées lors de l’agrégation. Le contrôle des empreintes ne refait pas les inférences.

| Livrable | État | Preuves et limites |
|---|---|---|
| L2.1 VLM | PARTIAL | Des essais réels antérieurs ont retenu 2 observations sur 5. La précision visuelle et la cohérence industrielle restent à valider. Le contrôle qualité local examine netteté et uniformité. |
| L2.2 Extraction multimodale | PARTIAL | Un manuel industriel admis en staging, 16 figures extraites. Les légendes et la pertinence technique ne sont pas systématiquement validées par un expert. |
| L2.3 Embeddings et recherche | PARTIAL | 32 vecteurs textuels et 12 visuels sur le manuel. BGE-M3 et CLIP restent dans des espaces séparés. Le corpus est trop limité pour une validation industrielle indépendante. |
| L2.4 Fusion et reranking | PARTIAL | RRF et reranking exécutés sur les recherches contrôlées. Trois requêtes de la fixture synthétique servent à vérifier le fonctionnement, pas la qualité industrielle. |
| L2.5 Données et adaptation | PARTIAL | 61 questions, 244 candidats réellement scorés et exportés en staging. Aucun label humain ni entraînement. Trois partitions indépendantes ne sont pas disponibles. |
| L2.6 Application | PARTIAL | Parcours et sorties structurées couverts par tests automatisés. La qualité du parcours photo sur un corpus industriel représentatif reste à démontrer. |

## Annotation automatique

L’analyse combine les signaux lexicaux, BGE-M3, reranker, équipement, famille et concordance avec les pages sources. Les scores sont des heuristiques non calibrées. Le contrôle des contradictions signale des conflits possibles et ne remplace pas une expertise technique.

Les 244 propositions comprennent 54 `relevant`, 152 `partially_relevant` et 38 `uncertain`. La file marque 190 candidats à revoir sur 60 questions. Le contrôle de comparaison a signalé 183 désaccords et une incohérence d’équipement. Aucun label n’est humainement validé. Les exports sont dans [annotation_quality](staging_l2/runs/global_01/annotation_quality/annotation_metrics.json), avec CSV de révision, manifeste et partitions provisoires.

Le graphe de dépendance documentaire relie les 61 questions. Les placer dans un seul groupe évite une fuite entre partitions mais laisse validation et test vides. Ces fichiers ne constituent pas un jeu prêt à entraîner. Le contrôle d’entraînement bloque à 0 exemple humain, sous le minimum de 800, avec classes et partitions insuffisantes. Aucun entraînement réalisé.

## Suite nécessaire

1. Faire réviser les propositions et leurs preuves par un technicien.
2. Ajouter des documents autorisés et des équipements indépendants pour constituer des partitions sans fuite.
3. Évaluer la recherche par photographie et la fidélité des citations sur des cas industriels indépendants.
4. Après autorisation explicite et contrôle des prérequis, entraîner le reranker puis comparer les trois configurations sur le test réservé.
