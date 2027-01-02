# MAINTiDOC — complément de réalisation des étapes 1 et 2

## Résultat

Le barème précédent reste utilisé. Les livrables partiels comptent pour 0,5, les terminés pour 1 et les non réalisés pour 0, à poids égal. Étape 1, 4/6 = 66,7 %. Étape 2, 3/6 = 50 %. Les améliorations ci-dessous ne suffisent pas à changer le statut complet d’un livrable. Ce barème est grossier et ne mesure pas la précision des modèles. Les anciennes évaluations sont conservées.

| Livrable | État | Nouvelle preuve et limite |
|---|---|---|
| L1.1 | DONE | Documentation existante conservée. |
| L1.2 | PARTIAL | OCR réel PyMuPDF/Tesseract sur page scannée et mixte de test, texte et page vérifiés. Découpage des tableaux par lignes avec en-tête répété. Tableaux industriels réels non validés. |
| L1.3 | PARTIAL | PGVector staging réel validé. Production arrêtée lors de ce passage. Qdrant demandé et métadonnées historiques incomplètes. |
| L1.4 | PARTIAL | P-200 et C-310 avec citations correctes et abstention hors corpus sur PostgreSQL de staging. Production indisponible pendant ce passage. |
| L1.5 | DONE | AppTest Streamlit réel avec API ASGI et base de staging, réponse et citation affichées. Navigateur non testé. |
| L1.6 | PARTIAL | Suite et contrôles de tests réussis. Cloisonnement des documents historiques sans métadonnées d’accès non garanti. |
| L2.1 | PARTIAL | Qwen réel sur un schéma technique. Trois observations retenues sur cinq, famille indéterminée et incertitude élevée après filtrage. Validation métier absente. |
| L2.2 | PARTIAL | Figures déjà extraites en staging, provenance conservée. Légendes de page non validées individuellement. |
| L2.3 | PARTIAL | CLIP local sondé en français et anglais sur deux concepts visuellement examinés. Qualité multilingue générale non établie. |
| L2.4 | PARTIAL | RRF et reranker déjà exécutés, sonde visuelle nouvelle sur 12 figures. Jugements incomplets, aucune référence industrielle indépendante suffisante. |
| L2.5 | PARTIAL | 244 candidats retraités avec contrôles numériques mieux circonscrits. Aucun label humain, partitions indépendantes insuffisantes, aucun entraînement. |
| L2.6 | PARTIAL | Parcours existants et tests conservés. Qualité photo et correspondance documentaire industrielle restent à démontrer. |

## OCR et ingestion

PyMuPDF utilise son moteur OCR intégré avec les fichiers linguistiques eng et fra de [tessdata_fast](https://github.com/tesseract-ocr/tessdata_fast). Aucun exécutable Tesseract Windows n’a été installé. Les fichiers locaux sont dans `staging_l2/ocr_resources/tessdata`.

SHA-256 eng `7D4322BD2A7749724879683FC3912CB542F19906C83BCC1A52132556427170B2`, fra `CED037562E8C80C13122DECE28DD477D399AF80911A28791A66A63AC1E3445CA`.

Le test réel du moteur OCR sur un PDF synthétique en mémoire a retrouvé « Pression de service 8 bar » avec les deux langues, ainsi que l’en-tête natif sur une page mixte. Un tableau synthétique a été détecté. [Résultats OCR](staging_l2/runs/progress_03/ocr/ocr_tables.json). L’ingestion locale de huit PDF a réussi en staging. Le seuil de page mixte repose sur une image couvrant au moins 75 % de la page et moins de 80 caractères natifs. Il ne détecte pas toutes les mises en page.

La [sonde sur les pages 12 et 14](staging_l2/runs/progress_08/ocr_document/ocr_document.json) du manuel réel a aussi exécuté l’OCR après rasterisation en mémoire. Les titres sont lisibles, une partie des libellés des schémas est mal reconnue. Ces pages n’étaient pas nécessairement des scans à l’origine.

## API et PostgreSQL

Le premier essai sur la configuration habituelle a échoué fonctionnellement, malgré HTTP 200. Le conteneur de production `projetag-db-1` était arrêté. Il n’a pas été redémarré. [Essai indisponible](staging_l2/runs/progress_05/live/live.json).

Une base isolée a été créée avec l’image PGVector déjà locale, sur le port 55439 lié à 127.0.0.1. Seuls les 12 passages de staging et leurs vecteurs locaux ont été chargés. Les appels de vérification ont utilisé PostgreSQL en lecture seule. Le conteneur `maintidoc-stage-7d01ff70efaf` a été arrêté après essai, son volume `maintidoc-stage-7d01ff70efaf-data` est conservé. Aucun volume de production n’a été monté.

[Résultats réels](staging_l2/runs/progress_06/live/live.json) avec API ASGI et AppTest, moteur Ollama et PGVector de staging

- P-200, 40 m3/h, manuel page 1, 131,465 s.
- C-310, 8 bar, manuel page 1, 132,083 s.
- ZYX-9999, abstention sans citation, 44,687 s.
- Streamlit AppTest, réponse et citation P-200, aucune exception, 129,113 s. La liaison HTTP est adaptée à ASGI pour le test.

Les durées incluent les chargements et dépendent de la machine. Le service de production doit être remis en ligne par décision de l’opérateur.

## Multimodalité et annotations

La [sonde CLIP réelle](staging_l2/runs/progress_02/visual_probe/visual_probe.json) classe le profil de locomotive au rang 2 en français et anglais. Les plaques signalétiques sont aux rangs 8 et 10. Les deux traductions ne sont pas indépendantes. Les cibles ont été examinées visuellement, sans validation industrielle et sans jugement exhaustif des autres figures.

Le [premier essai Qwen](staging_l2/runs/progress_02/vlm_figure/vlm.json) a attribué « pompe » à une locomotive. Le [second essai](staging_l2/runs/progress_03/vlm_figure/vlm.json) après correction a retenu trois observations sur cinq, en 192,55 s, avec famille indéterminée et incertitude élevée. Le filtre supprime les répétitions de descriptions numérotées identiques et ne conserve une famille que si elle apparaît dans les observations retenues. Cette cohérence textuelle ne prouve pas l’exactitude visuelle des descriptions.

Le contrôle des valeurs divergentes est désormais limité au même document, équipement explicite, caractéristique et unité. Les négations simples sont écartées du contrôle. [Nouveaux exports](staging_l2/runs/progress_02/annotation_quality/annotation_metrics.json) sur les 244 candidats déjà scorés localement donnent 56 propositions pertinentes, 152 partiellement pertinentes et 36 incertaines, contre 54, 152 et 38 auparavant. 188 candidats restent signalés, contre 190. Ces variations proviennent des règles et ne démontrent aucun gain de précision. Aucun modèle n’a été entraîné.

## Vérifications

[Suite finale](staging_l2/runs/progress_05/tests/global_tests.json) réussie, 151 tests unittest, 18 contrôles MCP, 26 workflow, pip check, contrôles globaux et maintenance. Les suites utilisent des simulations et services isolés. Un échec Windows de verrouillage SQLite a été corrigé dans le serveur de test par fermeture propre du workflow avant la fin du processus.

## Fichiers concernés

- Modifiés dans cette intervention — `document_text.py`, `l1_stage.py`, `l1_ocr_probe.py`, `maintidoc_pipeline.py`, `l2_annotation_quality.py`, `l2_automation.py`, `photo_analysis.py`, `test_global_automation.py`, `test_photo_analysis.py`, `test_agent_restart.py`.
- Créés — `l1_stage_db.py`, `l1_ocr_document_probe.py`, `l2_visual_probe.py`, `datasets/l2_visual_probe.json`, ressources linguistiques et sorties `staging_l2/runs/progress_02` à `progress_08`, présent rapport.
- `agent.py` a fait l’objet d’un essai de modification ensuite annulé, sans changement net de cette intervention.

## Suite

Faire valider les figures et les annotations par des techniciens, élargir les sources autorisées et séparer les ensembles sans fuite. Vérifier les pages scannées et tableaux de vrais manuels. Décider du traitement des droits historiques et du choix Qdrant. Le fine-tuning reste bloqué et exige une autorisation explicite. Aucun index de production modifié, aucun commit ou push.

## Reproduire les contrôles ciblés

~~~powershell
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
$env:OCR_TESSDATA = (Resolve-Path "staging_l2/ocr_resources/tessdata").Path
$env:OCR_LANGUAGE = "fra+eng"
.\venv\Scripts\python.exe -B l1_ocr_probe.py --out staging_l2/runs/ocr_nouveau
.\venv\Scripts\python.exe -B l1_ocr_document_probe.py --manifest staging_l2/runs/auto_02/documents/documents.json --pages 12 14 --out staging_l2/runs/ocr_document_nouveau
.\venv\Scripts\python.exe -B l2_visual_probe.py --embeddings staging_l2/runs/auto_02/industrial_embeddings/embeddings.json --queries datasets/l2_visual_probe.json --out staging_l2/runs/visuel_nouveau
~~~

Utiliser un nouveau répertoire de sortie pour conserver les résultats précédents. Le chargement PostgreSQL de staging exige un serveur dédié à l’identité et au port explicitement contrôlés par `l1_stage_db.py`.
