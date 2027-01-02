# MAINTiDOC — Automatisation de l’étape 2

## Résultat

L’automatisation est utilisable en staging. La validation industrielle et le fine-tuning restent bloqués. Aucun document ni vecteur n’a été intégré en production. Aucun modèle n’a été téléchargé, entraîné ou remplacé.

## Exécutions et preuves

- `staging_l2/runs/auto_01/` contient l’inférence réelle Qwen3-VL Instruct sur la photo Warman et les essais synthétiques. La photo de 2816 × 2112 a donné deux observations conservées sur cinq en 90,802 s. Leur exactitude reste à vérifier humainement. Une image uniforme a été rejetée. La variante floue a été évaluée par la qualité locale uniquement dans ce passage.
- `staging_l2/runs/auto_02/` contient le manifeste, les extractions, les vecteurs locaux, les annotations proposées, les sondages et les mesures. Le fichier `industrial_probe/sondages.json` provient d’un sondage exécuté après le pipeline.
- `staging_l2/runs/validation_final/tests/` contient les journaux du dernier passage, soit 148 tests unittest, 18 contrôles MCP, 26 contrôles workflow et `pip check` réussis. Les tests comprennent des simulations et services isolés. Ils ne constituent pas une validation industrielle.

## Documents et droits

Le second passage a recensé 39 fichiers Commons, dont 38 non admis et un manuel admis en staging. La fiche [du manuel de locomotive](https://commons.wikimedia.org/wiki/File:US-Army-Operator-and-Unit-Maintenance-Manual-Locomotive-Model-B-B-160-and-160-4GE747-A1-TM-55-2210-224-12.pdf) indique le domaine public américain pour une œuvre fédérale. La [section 105](https://www.law.cornell.edu/uscode/text/17/105) précise le cadre américain. Vérifier les droits applicables à toute autre diffusion.

Le manifeste `auto_02/documents/documents.json` conserve URL, auteur, date, taille et empreinte SHA-256. Le fichier admis compte 274 pages. Les documents aux droits incertains sont exclus. La piste fabricant [SPX FLOW](https://www.spxflow.com/assets/original/apv-pumps-centrifugal-wsplus-381497-iom-us.pdf) n’a pas été téléchargée, faute de licence vérifiée.

## Extraction et espaces vectoriels

Les 30 premières pages du manuel ont été examinées, produisant 54 fragments textuels et 16 figures ou rendus de pages. Les identifiants, pages, provenance, empreintes et miniatures sont conservés. Une légende de page ne constitue pas une description vérifiée de chaque figure. Les figures sans légende restent non décrites.

L’index de staging sérialisé a encodé 32 fragments et 12 figures, limites destinées à contenir les ressources. BGE-M3 produit 1024 dimensions et CLIP standard 512. Les vecteurs sont contrôlés pour leur dimension, leur norme et leurs valeurs finies. Les espaces ne sont jamais concaténés. La recherche utilise le filtrage de staging, la déduplication par document/page, RRF et le reranker initial local.

Deux questions françaises et une image déjà indexée ont été sondées sur le manuel. L’auto-correspondance facilite la recherche visuelle. Aucune pertinence indépendante n’a été annotée, donc aucun score industriel de qualité n’est publié. Les trois schémas synthétiques permettent seulement de vérifier le fonctionnement. Sur ce petit essai, nDCG@5 texte vaut 0,710 sans reranking et 1,000 avec reranking, et nDCG@5 combiné vaut 0,877 et 1,000. Les résultats complets, dont Precision@5, Recall@5 et MRR@10, sont dans `auto_02/fixture_search/recherche.json`.

## Annotations et entraînement

Les 61 propositions ont été examinées automatiquement. Les 244 candidats reçoivent 21 propositions de confiance lexicale haute et 223 de confiance basse. Ces valeurs sont heuristiques et non calibrées. La file de revue contient 48 propositions à faible marge. Aucun exemple humain n’a été validé. Aucun label automatique ne devient une vérité terrain.

Le préflight bloque l’entraînement faute de 800 exemples vérifiés, de splits indépendants et de classes validées. Les contrôles de fuite et de cohérence sont disponibles dans le pipeline. Aucune comparaison avec un modèle adapté n’a été exécutée.

## Ressources et limites

Les encodeurs sont exécutés séquentiellement dans des processus courts, sur CPU, en lots de deux lorsque pris en charge. L’encodage industriel a pris 62,592 s avec un pic RSS échantillonné de 1 868 804 096 octets. Le processus du serveur Ollama n’est pas inclus dans les mesures mémoire. Les mesures incluent les chargements. La qualité de netteté et le filtrage lexical du VLM restent heuristiques. Un seuil de netteté non calibré peut rejeter des images utiles.

## État des livrables

Les pourcentages restent les estimations précédentes, sans conversion automatique des tests en validation métier.

| Livrable | Estimation | État | Limite |
|---|---:|---|---|
| L2.1 | 75 % | PARTIEL | Inférence réelle, exactitude non vérifiée |
| L2.2 | 60 % | PARTIEL | Une source admise, extraction limitée à 30 pages |
| L2.3 | 80 % | PARTIEL | Vecteurs locaux validés techniquement, qualité CLIP français non établie |
| L2.4 | 85 % | PARTIEL | RRF et reranker exécutés, évaluation indépendante manquante |
| L2.5 | 35 % | PARTIEL | 0 annotation humaine, entraînement bloqué |
| L2.6 | 80 % | PARTIEL | Quatre contrôles structurés réussis sur preuves fictives |

Moyenne non pondérée 415 / 6 = 69,2 %. Elle ne constitue pas un taux de réussite expérimental.

## Actions restantes

Faire relire les propositions, ajouter des documents aux droits vérifiés, définir des requêtes et jugements industriels indépendants, puis réévaluer. Un entraînement coûteux et toute intégration en production nécessitent une autorisation. Le modèle adapté doit être évalué sur un ensemble tenu à l’écart.
