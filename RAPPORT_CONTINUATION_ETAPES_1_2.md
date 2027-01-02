# MAINTiDOC — continuation des étapes 1 et 2

## Bilan

Étape 1 **66,7 %**, étape 2 **50 %**. Barème historique conservé, six livrables de poids égal, DONE = 1, PARTIAL = 0,5, autres = 0. Les essais supplémentaires ne valident pas à eux seuls un livrable entier. Les anciennes estimations restent disponibles dans [le complément précédent](RAPPORT_COMPLEMENT_PROGRESS_ETAPES_1_2.md).

| Livrable | État | Résultat et limite |
|---|---|---|
| L1.1 | DONE | Architecture documentée. |
| L1.2 | PARTIAL | OCR mixte et tableaux détectés sur manuel réel, contrôle métier des tableaux restant à faire. |
| L1.3 | PARTIAL | PGVector staging vérifié, production inchangée, droits historiques incomplets et Qdrant non migré. |
| L1.4 | PARTIAL | P-200, C-310 et abstention vérifiés sur staging ; qualité générale des preuves encore limitée. |
| L1.5 | DONE | AppTest réel raccordé à l’API ASGI, sans navigateur interactif. |
| L1.6 | PARTIAL | Filtrage préalable PGVector contrôlé, classification historique à faire. |
| L2.1 | PARTIAL | Qwen réel, deux observations retenues sur cinq, exactitude métier non certifiée. |
| L2.2 | PARTIAL | Douze nouvelles figures encodées en staging, légendes non validées. |
| L2.3 | PARTIAL | CLIP testé sur deux concepts seulement. |
| L2.4 | PARTIAL | RRF et reranker mesurés sur huit questions, corpus trop étroit. |
| L2.5 | PARTIAL | 244 propositions, 0 validation humaine, entraînement non autorisé. |
| L2.6 | PARTIAL | Application existante conservée, validation photographique métier à compléter. |

## Étape 1

Le filtrage d’accès est appliqué avant la recherche vectorielle et vérifié après récupération. Les métadonnées absentes ou inconnues sont refusées. Le [contrôle réel](staging_l2/runs/access_filter_01/access_live.json) sur PGVector staging retourne respectivement 4, 10, 12 et 0 passages pour public, technicien, responsable et rôle inconnu. Le [relevé historique](staging_l2/runs/access_inventory_01/access_inventory.json) identifie 31 passages et 5 images de `testMain.pdf` sans accès explicite. Ils ne sont plus accessibles par ce parcours tant que leur classement n’est pas décidé. Ce relevé ne prouve pas l’état actuel de la production, restée arrêtée.

La détection des pages mixtes accepte jusqu’à 399 caractères natifs lorsque l’image couvre au moins 75 % de la page. La [sonde OCR](staging_l2/runs/ocr_mixed_01/ocr_document.json) a extrait le texte des pages 3 et 6 du manuel de locomotive rasterisées en mémoire avec en-tête natif. Ces pages sont des simulations de scans à partir d’un manuel réel. Les [sept tableaux détectés](staging_l2/runs/tables_01/tables.json) sur les pages 31 à 40 restent à vérifier quant aux cellules et unités.

La [vérification applicative](staging_l2/runs/access_live_01/live/live.json) a obtenu 40 m3/h pour P-200 et 8 bar pour C-310, citations page 1 des manuels correspondants. La question ZYX-9999 a donné une abstention sans citation. AppTest a affiché la citation P-200. PostgreSQL était en lecture seule et le raccord HTTP Streamlit était adapté vers ASGI.

## Étape 2

La [mesure sans expansion](staging_l2/runs/holdout_01/holdout.json) et la [mesure bilingue](staging_l2/runs/holdout_02/holdout.json) utilisent huit questions sur un manuel distinct du corpus historique. Les citations de référence sont présentes dans le PDF, avec questions rédigées par l’assistant. Le vocabulaire a été ajusté sur ce manuel, qui constitue désormais un jeu de développement.

| Configuration | nDCG@5 initial | nDCG@5 expansion | MRR@10 initial | MRR@10 expansion |
|---|---:|---:|---:|---:|
| Lexical | 0,258 | 0,587 | 0,219 | 0,544 |
| BGE | 0 | 0 | 0 | 0 |
| RRF | 0,116 | 0,173 | 0,085 | 0,196 |
| RRF puis reranker | 0,329 | 0,658 | 0,313 | 0,625 |

L’expansion reste expérimentale et n’est pas activée dans le RAG de production. La faiblesse de BGE et de RRF sur cet essai appelle une analyse sur d’autres manuels. La [sonde CLIP](staging_l2/runs/clip_bilingual_01/clip_bilingual.json) conserve le rang 2 du profil de locomotive et fait passer les plaques du rang 8 au rang 7. Deux concepts ne suffisent pas à établir une amélioration générale.

Les [figures extraites](staging_l2/runs/figures_04/figures.json) et leur [index CLIP](staging_l2/runs/figures_04/index/figure_index.json) sont limités au staging. Les doublons exacts du lot précédent sont exclus de l’index. La [file de revue](staging_l2/runs/annotations_03/annotations_a_revoir.csv) pondère les problèmes de provenance et de contradiction. Les 244 propositions restent automatiques, avec 188 candidats signalés et aucune validation humaine.

L’[essai Qwen réel](staging_l2/runs/vlm_filter_01/vlm.json) sur Warman a retenu 2 observations sur 5 en 166,344 s. Le filtre écarte notamment les formulations spéculatives. La justesse visuelle et la mémoire du serveur Ollama ne sont pas mesurées par ce filtre.

## Tests et reproduction

Les [tests de continuation](staging_l2/runs/continuation_02/tests/global_tests.json) comprennent unittest, MCP, workflow, contrôles globaux, maintenance et pip check. Les suites associent simulations et services isolés. Les essais réels sont détaillés séparément ci-dessus.

Avec les modèles locaux présents, choisir un identifiant neuf pour une nouvelle exécution.

```powershell
Set-Location D:\projetAG
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.\venv\Scripts\python.exe -B maintidoc_pipeline.py --run-id continuation_reprise --holdout --bilingual --figure-batch
```

Les checkpoints vérifient les empreintes et permettent de reprendre avec le même identifiant et les mêmes options. Le manuel et les vecteurs de référence doivent déjà exister dans `staging_l2/runs/auto_02`. Les contrôles live exigent les services et une configuration explicite du staging.

## Suite

Faire classer les accès historiques par un responsable, obtenir des documents industriels autorisés supplémentaires et des jugements indépendants de techniciens. Vérifier les tableaux et les observations visuelles. Évaluer les trois configurations sur des partitions sans fuite avant toute demande d’autorisation de fine-tuning. Aucun entraînement, téléchargement de modèle, commit, push, changement de données ou réindexation de production n’a été réalisé.
