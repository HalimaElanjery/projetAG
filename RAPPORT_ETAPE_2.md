# MAINTiDOC — Rapport de validation de l’étape 2

## Automatisation de staging

Voir [le rapport d’automatisation](RAPPORT_AUTOMATISATION_ETAPE_2.md) et les résultats dans `staging_l2/runs/auto_02`. Le manuel de locomotive admis en staging a permis une extraction et des sondages réels. Les jugements indépendants manquent toujours. Les 148 tests unittest, 18 contrôles MCP et 26 contrôles workflow du passage final réussissent. Les mesures VLM réelles sont dans `auto_01/vlm`.

Les estimations historiques restent à 69,2 % en moyenne. Aucun fine-tuning ni changement de l’index de production.

## Intervention de finalisation complémentaire

**Verdict PARTIEL.** La recherche textuelle et les mécanismes multimodaux restent utilisables localement. Les preuves manquent pour la pertinence industrielle des figures et pour un reranker adapté. Aucun entraînement n’a été lancé.

### Corrections réalisées

| Fichiers | Raison |
|---|---|
| photo_analysis.py, test_photo_analysis.py | Exclure les images uniformes, répétitions et certaines affirmations de matière, fixation ou diagnostic non vérifiées. Marquer les résultats filtrés comme incertains. |
| pdf_figures.py, ingest.py, multimodal_search.py, test_pdf_figures.py | Dédupliquer les octets raster sur une page, attribuer une identité stable par document, version, page et contenu, normaliser les vecteurs CLIP des futures ingestions. |
| agent.py | Réutiliser la recherche texte-image CLIP avec contrôle d’accès explicite, y compris pour les évaluations. |
| prepare_l2_dataset.py, train_l2_reranker.py, test_l2_pipeline.py | Accepter des annotations graduées cohérentes 0/1/2 en plus des labels binaires et les convertir en cibles souples. |
| eval_l2_comparison.py | Comparer les modes texte, visuel et combiné, calculer Precision@5 et nDCG gradué si les labels existent, isoler la collecte des candidats et limiter les lots du reranker à 2. |
| resultats_l2_validation.json, resultats_l2_texte_mesure.json | Mesure textuelle actualisée. L’ancienne valeur reste dans resultats_l2_controle.json et l’historique précédent est conservé. |
| GUIDE_DEMONSTRATION.md, RAPPORT_ETAPE_2.md | Procédure et résultats actualisés. |

Aucune ingestion réelle ni modification des vecteurs existants. Les identifiants de figure ajoutés concernent les futures ingestions autorisées.

### Mesures et tests

- 138 tests unittest réussis, 18/18 contrôles MCP et 26/26 contrôles workflow réussis. Ces tests incluent des simulations et des services de test isolés. La syntaxe de 54 fichiers Python, pip check et git diff --check sont valides.
- Sur deux questions françaises réelles, CLIP standard a retourné zéro figure autorisée dans chaque cas. La fusion de figures a également retourné zéro. Les cinq figures existantes n’ont pas de niveau d’accès explicite. Ces essais ne mesurent pas la pertinence industrielle.
- FastAPI et Streamlit ont démarré sur les ports temporaires 18000 et 18501, contrôles de santé HTTP 200. Les seuls processus de test ont ensuite été arrêtés.
- API réelle avec PostgreSQL en lecture seule : /ask a répondu 8 bar avec manuel_compresseur_c310.pdf page 1 en 50,47 s. /ask-photo avec description manuelle a répondu HTTP 200, incertitude élevée, aucune citation en 227,02 s. La photo seule et le VLM ont été testés séparément.
- /ask-photo avec Qwen et la photo Warman a aussi répondu HTTP 200 en 145,61 s. Deux observations conservées, incertitude élevée, aucune citation. La référence était déclarée inconnue. La pertinence documentaire de la photo demeure non démontrée.
- Le premier essai de reranking a échoué avec une allocation CPU insuffisante. La collecte isolée et les lots de deux ont permis une nouvelle mesure sur 30 questions historiques. Temps moyens de récupération 643 ms et reranking 402 ms, hors chargement initial, en mode mémoire non isolée pour la collecte.
- Une image blanche a provoqué des descriptions inventées par le VLM. Le contrôle ajouté renvoie désormais une liste vide et une famille indéterminée pour une image uniforme, sans appel VLM. Les images floues restent difficiles à interpréter.
- Une première série d’inférences réelles a rencontré HTTP 500, `std::bad_alloc`, sur la photo et sa variante floue. Une nouvelle inférence isolée sur Warman a abouti en 87,93 s. Le VLM a notamment nommé un rotor sans preuve visible. Le filtre final, vérifié par rejeu de cette sortie, conserve deux descriptions et écarte celle du rotor. Il ne garantit pas l’exactitude des observations restantes.

| Configuration textuelle | nDCG@5 | MRR@10 | Recall@5 | Precision@5 |
|---|---:|---:|---:|---:|
| Sans reranker | 0,6082 | 0,4926 | 0,9667 | 0,1933 |
| Initial | 0,8985 | 0,8639 | 1,0000 | 0,2000 |
| Adapté | Non évalué | Non évalué | Non évalué | Non évalué |

Precision@5 utilise un dénominateur fixe de 5, même si moins de résultats sont disponibles. Les 30 annotations historiques restent non confirmées par un expert. Les modes visuels ne disposent pas de références industrielles évaluables.

### Données et sources candidates

Le fichier datasets/l2_a_valider.jsonl contient 61 questions en attente, 244 candidats, 0 label renseigné, 0 question vérifiée et 0 affectation train/validation/test. Les trois ensembles restent à constituer par séparation des documents et équipements. La validation refuse également les textes identiques entre ensembles. Les labels gradués sont facultatifs et doivent être renseignés pour tous les candidats d’une question avec relevance_grade 0, 1 ou 2 et relevance cohérent.

Le [manuel SPX APV Ws+](https://www.spxflow.com/assets/original/apv-pumps-centrifugal-wsplus-381497-iom-us.pdf) et le [manuel APV WHP+](https://www.spxflow.com/assets/pdf/apv-pumps-centrifugal-whpplus-gb.pdf) sont des candidats constructeurs illustrés. Leur disponibilité publique ne prouve pas les droits de réutilisation. Aucun document n’a été téléchargé ou indexé. Vérifier les droits et obtenir l’autorisation avant intégration.

### Statuts et avancement

| Livrable | Ancien % | Nouveau % | Preuves et limites | Statut |
|---|---:|---:|---|---|
| L2.1 | 75 | 75 | Inférence réelle possible, filtrage et cas uniforme testés. Fiabilité industrielle non démontrée, mémoire instable. | PARTIEL |
| L2.2 | 60 | 60 | Extraction et identité renforcées, figures industrielles autorisées absentes. | PARTIEL |
| L2.3 | 80 | 80 | Vecteurs réels 1024/512, repli CLIP standard. Qualité multilingue non validée. | PARTIEL |
| L2.4 | 85 | 85 | Mesures textuelles réelles, absence de vérité terrain visuelle indépendante. | PARTIEL |
| L2.5 | 35 | 35 | Préparation et garde-fous améliorés, aucun label validé ni entraînement. | PARTIEL |
| L2.6 | 80 | 80 | Citations et abstention testées, limites de preuve photographique persistantes. | PARTIEL |

Moyenne simple des six estimations, 415 / 6 = 69,2 %. Les corrections ne remplacent pas les validations humaines et industrielles manquantes. Ces pourcentages ne sont pas des taux de réussite.

### Suite et sécurité

1. Obtenir des manuels illustrés et leurs droits, préparer un plan d’indexation et demander l’autorisation avant toute écriture en base.
2. Faire relire les 61 propositions, ajouter des questions indépendantes et établir les trois ensembles. Aucun label n’a été fabriqué.
3. Après validation des données, décider du fine-tuning et comparer les trois configurations sur le test indépendant.
4. Contrôler les photos réelles avec un expert. La mémoire maximale n’a pas été mesurée.

Aucune suppression de données, réinitialisation, migration, réindexation, installation, récupération de modèles, modification des droits stockés, commit ou push pendant cette intervention. Les accès PostgreSQL des essais réels ont été forcés en lecture seule. Les contrôles d’accès applicatifs aux figures restent actifs.

---

## Historique précédent

## Contrôle complémentaire — recherche visuelle et sécurité

**Verdict PARTIEL.** Les recherches et l’API ont été testées avec les services locaux. Les figures indexées restent exclusivement académiques et sans niveau d’accès explicite. Elles sont donc exclues de la recherche photo et de l’endpoint de consultation. Aucune donnée PostgreSQL n’a été modifiée pendant ce contrôle.

### Changements

| Fichiers | Motif |
|---|---|
| common.py, model_worker.py | Encodage CLIP d’une photo en mémoire, dans le processus isolé en mode mémoire réduite. |
| multimodal_search.py, agent.py | Ajout de la recherche image-image à la fusion RRF, contrôle des droits et exclusion des descriptions générées d’image comme preuves textuelles. |
| image_access.py, api.py | Consultation d’une figure limitée aux chemins indexés et autorisés, avec rôle authentifié si nécessaire. |
| prepare_l2_dataset.py, train_l2_reranker.py | Contrôle des recouvrements de documents, textes et équipements entre ensembles ; résolution locale du modèle initial. Aucun entraînement. |
| test_l2_pipeline.py, test_multimodal_search.py, test_model_worker.py, test_photo_analysis.py, test_image_access.py | Régressions de fusion, dimensions, preuves, accès et séparation des données. |
| resultats_l2_controle.json, resultats_l2_validation.json | Nouvelle évaluation réelle. L’ancien fichier est archivé à l’identique dans resultats_l2_validation_historique.json, avec empreinte vérifiée. |
| RAPPORT_ETAPE_2.md, GUIDE_DEMONSTRATION.md | Résultats et procédure actualisés. |

### Évaluations réalisées

- 131 tests unittest réussis, 18 contrôles MCP et 26 contrôles workflow réussis. Les tests automatisés utilisent notamment des simulations et des bases de test isolées.
- pip check et git diff --check réussis. FastAPI /health et Streamlit /_stcore/health ont répondu HTTP 200 sur des ports temporaires.
- PostgreSQL a été interrogé en lecture seule. Extraction de testMain.pdf, pages 2 à 5, respectivement 1, 1, 3 et 1 éléments extraits ou rendus.
- Photo Warman réelle : CLIP a produit 512 composantes de norme 1 en 11,69 s. Les cinq voisins bruts provenaient de testMain.pdf, scores cosinus 0,477 à 0,589. Aucun voisin autorisé sans métadonnée access.
- POST /ask réel : 8 bar, manuel_compresseur_c310.pdf, page 1, HTTP 200, 45,32 s.
- POST /ask-photo réel : HTTP 200, 127,24 s, cinq observations visuelles, incertitude élevée et aucune citation. Les affirmations de matière, fixation et position restent non confirmées. Le repli descriptif suppose que la référence est déclarée inconnue.
- Évaluation réelle sur 30 questions historiques, même pool par configuration, détails dans resultats_l2_controle.json. Les annotations ne constituent pas un jeu industriel indépendant validé.

### Commandes de vérification

Dans PowerShell, avec les modèles déjà présents en cache et PostgreSQL disponible :

~~~powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:MAINTIDOC_MODEL_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
$env:MKL_NUM_THREADS = "1"
$env:PGOPTIONS = "-c default_transaction_read_only=on"
.\venv\Scripts\python.exe -B -m unittest -q test_model_paths test_model_worker test_pdf_figures test_photo_ui test_photo_api test_photo_analysis test_l2_pipeline test_rerank_integration test_multimodal_search test_multimodal_integration test_validation_l1_4 test_document_text test_agent_api test_agent_restart test_ticket_ui test_mcp_client_unit test_enterprise_adapters test_image_access
.\venv\Scripts\python.exe -B test_mcp.py
.\venv\Scripts\python.exe -B test_workflow.py
.\venv\Scripts\python.exe -B -m pip check
git diff --check
$env:MAINTIDOC_LOW_MEMORY = "0"
.\venv\Scripts\python.exe -B eval_l2_comparison.py --data eval_set_hard.json --legacy --out resultats_l2_nouvelle_mesure.json
~~~

Le nom de sortie de l’évaluation doit être nouveau. Les essais API réels ont utilisé FastAPI TestClient et les services locaux, avec la création des tables désactivée et PostgreSQL en lecture seule. Les contrôles de démarrage ont utilisé Uvicorn et Streamlit sur les ports 18000 et 18501, puis arrêté uniquement les processus de test.

| Configuration | nDCG@5 | MRR@10 | Recall@5 |
|---|---:|---:|---:|
| Sans reranker | 0,6082 | 0,4926 | 0,9667 |
| Initial | 0,8985 | 0,8639 | 1,0000 |
| Adapté | Non évalué | Non évalué | Non évalué |

### Avancement

| Livrable | Ancien % | Nouveau % | Justification | Statut |
|---|---:|---:|---|---|
| L2.1 | 75 | 75 | Inférence réelle, exactitude visuelle non établie. | PARTIEL |
| L2.2 | 60 | 60 | Extraction démontrée, figures industrielles absentes. | PARTIEL |
| L2.3 | 80 | 80 | Image-image réelle, aucun voisin industriel autorisé ; CLIP multilingue absent. | PARTIEL |
| L2.4 | 85 | 85 | Comparaison réelle, pas de mesure industrielle indépendante. | PARTIEL |
| L2.5 | 35 | 35 | 61 propositions non validées, aucun entraînement. | PARTIEL |
| L2.6 | 80 | 80 | Citations texte vérifiées sur C-310 ; photo sans preuve documentaire compatible. | PARTIEL |

Moyenne arithmétique non pondérée des six estimations, soit 415 / 6 = 69,2 %. Les corrections techniques ne suffisent pas à augmenter les estimations de validation.

### Limites et priorités

1. Fournir des manuels industriels autorisés avec figures et métadonnées d’accès, puis demander l’autorisation d’indexation. Les figures existantes sans access restent bloquées.
2. Faire annoter des exemples indépendants et séparer documents, équipements et textes entre ensembles avant tout entraînement.
3. Vérifier les observations VLM sur des photos de référence. Le CLIP multilingue local est absent et le repli standard ne démontre pas la qualité en français.
4. Refaire l’évaluation industrielle après validation des données. Mémoire maximale non mesurée. Aucune migration, aucun téléchargement de modèle et aucun entraînement pendant ce contrôle.

---

## Historique de validation précédent

## Verdict

**PARTIEL.** Le parcours réel texte–photo–texte a abouti sur cette machine. L’analyse photographique reste indicative et aucune figure industrielle n’est indexée. Aucun reranker adapté ni jeu indépendant de 800 exemples vérifiés n’est disponible.

## Diagnostic initial et architecture

| Livrable | Estimation | Statut | Preuve et limite |
|---|---:|---|---|
| L2.1 VLM | 75 % | PARTIEL | Qwen3-VL Instruct a analysé une photo réelle dans l’API. Certaines descriptions de matériaux et de position restent non confirmées. |
| L2.2 Figures PDF | 60 % | PARTIEL | Extraction raster et rendu des pages à légendes vectorielles testés. Les 5 images en base proviennent de l’article académique testMain.pdf. |
| L2.3 Embeddings | 80 % | PARTIEL | BGE-M3 1024 et CLIP standard 512 exécutés localement. CLIP multilingue non installé et qualité française non établie. |
| L2.4 Fusion et reranking | 85 % | PARTIEL | RRF et reranker exécutés sur les candidats réels. Les documents et pages sont conservés. La pertinence industrielle visuelle reste à mesurer. |
| L2.5 Fine-tuning | 35 % | PARTIEL | Format d’annotation, entraînement et comparaison préparés. 61 propositions en attente, aucun entraînement ni modèle adapté. |
| L2.6 Réponses structurées | 80 % | PARTIEL | API texte et photo réelles, validation Pydantic et secours manuel. Une réponse peut rester sans citation si la preuve manque. |

Les pourcentages sont des estimations de couverture des critères et des preuves, avec une pénalité pour les validations réelles manquantes. Ils ne représentent pas un taux de réussite statistique.

Le texte passe par BGE-M3 puis PGVector. La recherche de figures associe les descriptions textuelles et CLIP, fusionne les rangs par RRF, déduplique et reranke. Les contrôles de rôle, de famille, de modèle et de preuve précèdent la sélection des citations. Le VLM produit une observation Pydantic indépendante de la preuve documentaire. Streamlit transmet la photo, la question et les précisions facultatives à FastAPI.

## Données et correction ciblée de l’index

Avant réparation, 43 passages de dimension 1024 et 5 images de dimension 512 ont été constatés. Le cosinus entre les 43 vecteurs textuels stockés et le recalcul BGE-M3 sur leur propre texte variait de 0,2715 à 0,4051, médiane 0,3622. La provenance des anciens vecteurs n’a pas été établie. Pour le passage C-310, le vecteur recalculé atteint un cosinus de 0,9177 avec la question de pression.

Une sauvegarde des 43 lignes et anciens vecteurs a été créée dans venv/embedding-backups/text_chunks_20270102T040658210251Z.json avant mise à jour transactionnelle de la seule colonne embedding. SHA-256 426c7ec56e0cb68e086479f95c6cafde25f26a22ae01be0ed269c461e2be0f43. Les identifiants, textes, métadonnées et images sont restés inchangés. Aucun document supprimé ni réindexé depuis son PDF. Le script repair_text_embeddings.py fonctionne en lecture seule sans l’option --apply. Ne pas relancer --apply sans diagnostic et sauvegarde.

## Modèles et ressources

BGE-M3 a été restauré dans venv/model-cache depuis le dépôt officiel BAAI/bge-m3, révision 5617a9f61b028005a4858fdac845db406aefb181. Le fichier pytorch_model.bin de 2 271 145 830 octets a été vérifié par SHA-256 b5e0ce3470abf5ef3831aa1bd5553b486803e83251590ab7ff35a117cf6aad38. Le client Hugging Face a rencontré une erreur mémoire puis un blocage. Le transfert HTTP officiel repris et vérifié a abouti. Les poids CLIP et mmarco-mMiniLMv2-L12-H384-v1 étaient déjà disponibles dans le cache Hugging Face de l’utilisateur. Ils n’ont pas été téléchargés à nouveau.

Ollama 0.40.26 a exécuté qwen3-vl:2b-instruct et llama3.2:3b. Le traitement simultané a provoqué des erreurs 500 et un échec d’allocation CPU_REPACK. Le mode mémoire réduite isole l’encodage BGE des requêtes dans un processus court, libère CLIP et le reranker après usage et demande à Ollama de libérer les modèles après réponse. Les requêtes BGE sont limitées à un processus simultané. Ce choix augmente la latence. Les réponses ne sont pas garanties si la mémoire virtuelle Windows est insuffisante.

Aucune bibliothèque Python n’a été installée. pip check est réussi. Le CLIP multilingue est absent du cache et le repli standard est explicite. Les espaces d’embeddings textuel et visuel ne sont pas comparés directement.

## Figures et recherche réelle

Les PDF de data/docs sont des documents de démonstration synthétiques sans figure industrielle exploitable. Sur testMain.pdf, l’extraction a détecté des images raster et des pages rendues. Ce document académique ne valide pas la recherche industrielle. Les tests PDF synthétiques couvrent les figures vectorielles et raster.

CLIP a produit des vecteurs normalisés de dimension 512 pour une question française et une photo réelle. La recherche sur les cinq images a renvoyé des pages de testMain.pdf pour la photo de pompe, sans correspondance industrielle. Cette proximité visuelle ne constitue pas une preuve documentaire.

## Évaluation réelle

resultats_l2_validation.json contient les 30 questions historiques de eval_set_hard.json, leur empreinte, les classements, les durées et les empreintes des candidats. Les deux configurations ont utilisé le même pool, avec filtre de famille. Les annotations historiques sont marquées vérifiées mais leur provenance et leur indépendance ne sont pas établies.

| Configuration | nDCG@5 | MRR@10 | Recall@5 |
|---|---:|---:|---:|
| Sans reranker | 0,6082 | 0,4922 | 0,9667 |
| Reranker initial | 0,9008 | 0,8667 | 1,0000 |
| Reranker adapté | Non évalué | Non évalué | Non évalué |

Temps moyens mesurés avant l’isolation BGE par processus, hors chargement initial des modèles : récupération 315 ms, reranking 563 ms. Les temps de l’application actuelle incluent les chargements locaux et sont nettement supérieurs. Ces mesures ne démontrent pas la qualité sur des documents industriels indépendants.

Les 61 propositions de datasets/l2_a_valider.jsonl restent en attente de validation humaine. Aucun label n’a été inventé. L’entraînement refuse un jeu insuffisamment validé. Aucun fine-tuning n’a été lancé.

## Essais et résultats

- 123 tests unittest réussis, 0 échec, 0 erreur. Ils comprennent des simulations des services, les tests PDF synthétiques, de recherche, citations, API et interface Streamlit par AppTest.
- 18/18 contrôles MCP et 26/26 contrôles workflow réussis sur les environnements de test. Aucun ticket industriel réel créé.
- pip check réussi, git diff --check réussi. La syntaxe des 52 fichiers Python modifiés ou non suivis a été compilée en mémoire.
- Uvicorn et Streamlit ont démarré sur des ports temporaires et leurs points de santé ont répondu. Après réparation, les 43 identifiants, textes et métadonnées sont inchangés par rapport à la sauvegarde. Les 43 vecteurs ont changé et gardent 1024 dimensions.
- PGVector et modèles réels utilisés pour l’évaluation et les recherches. Les contrôles API réels ont utilisé FastAPI TestClient avec PostgreSQL en lecture seule, hors réparation ciblée documentée ci-dessus.
- POST /ask sur la pression C-310 a retourné 8 bar, manuel_compresseur_c310.pdf page 1. La première tentative avait échoué à cause d’un index incompatible et d’erreurs mémoire Ollama.
- POST /ask-photo avec Warman_centrifugal_pump.jpg a retourné cinq observations, incertitude élevée et aucune citation inventée. Durée mesurée 117,53 s. Le premier appel texte de cette séquence a pris 46,80 s. Une seconde question sur le débit a abouti à une abstention malgré la présence de la valeur en base. La génération et la validation doivent encore être améliorées.
- Le secours par description manuelle a été testé sur l’API. L’essai interactif complet dans un navigateur reste à réaliser sur cette version.

## Fichiers de cette intervention

Code et configuration : agent.py, api.py, app.py, common.py, db_config.py, ingest.py, pdf_figures.py, photo_analysis.py, vlm_config.py, rerank.py, eval_l2_comparison.py, model_paths.py, model_worker.py, repair_text_embeddings.py.

Tests : test_model_paths.py, test_model_worker.py, test_pdf_figures.py, test_photo_ui.py, test_photo_analysis.py, test_photo_api.py, test_rerank_integration.py, test_validation_l1_4.py.

Documentation et résultats : RAPPORT_ETAPE_2.md, GUIDE_DEMONSTRATION.md, resultats_l2_validation.json. Le dépôt comportait déjà d’autres modifications et fichiers non suivis. Ils ont été conservés.

## Limites et suite

1. Fournir des manuels industriels autorisés avec figures et légendes, puis vérifier leur indexation ciblée.
2. Faire annoter les propositions, séparer les équipements et documents entre entraînement et test et contrôler les négatifs.
3. Entraîner un reranker uniquement après validation des données, puis comparer les trois configurations sur un test indépendant.
4. Confirmer les observations visuelles sur plusieurs photos. La liste produite par Qwen peut contenir des erreurs de matière ou de position.
5. Vérifier la mémoire virtuelle Windows si Ollama signale une erreur 500 ou CPU_REPACK. Aucun réglage système n’a été modifié.
6. Les contrôles des étapes 1 et 3 sont couverts par les tests de régression ci-dessus. Aucun changement du mécanisme d’approbation des tickets, aucune migration ni commit ou push.

## Reproduction

Voir GUIDE_DEMONSTRATION.md. Pour reproduire les métriques, utiliser un nouveau nom de sortie avec eval_l2_comparison.py et le jeu historique. Les résultats ne valent que pour les annotations et le corpus utilisés.


