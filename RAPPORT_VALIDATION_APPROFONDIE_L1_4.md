# Validation approfondie de L1.4

## Verdict

**PARTIEL.** Les 50 tests automatisés sélectionnés réussissent, ainsi que les 19 contrôles du script structuré. Une relance réelle après changement de sujet donne la bonne valeur et la bonne page. La justification reste lexicale et une reformulation réelle a entraîné une abstention dont la réponse attendue reste ambiguë. La fiabilité générale des citations et des relances n'est donc pas suffisamment démontrée pour déclarer CONFORME.

## Vérifications et état initial

- Examen de `agent.py`, `test_document_text.py`, `test_rerank_integration.py` et `RAPPORT_FINAL_COMPLETION_ETAPE_1.md`, ainsi que du contrat API et des sorties structurées.
- Le routeur choisit la recherche textuelle ou image par mots-clés, puis l'agent en cas ambigu. Le reranking reste exécuté par `retrieve`. Les limites configurées sont `AGENT_RECURSION_LIMIT` et `LLM_TIMEOUT_SECONDS`. Le délai HTTP ne borne pas la durée totale.
- Le contrôle précédent réunissait les mots et chiffres sur toute la réponse. Il pouvait accepter une action différente, une négation inversée, des chiffres intervertis ou une seconde affirmation non étayée.
- La résolution précédente pouvait reprendre une ancienne famille d'équipement après un changement de sujet. Une erreur du LLM pouvait remonter jusqu'à l'API.

## Corrections et sauvegardes

Les quatre fichiers examinés ont été copiés avant correction dans `sauvegarde_l1_4_validation`. Les fichiers modifiés sont `agent.py` et `test_rerank_integration.py`. Le fichier `test_validation_l1_4.py` et ce rapport ont été ajoutés. Le rapport précédent est conservé.

- La sélection examine chaque phrase contre une phrase de passage, avec mots, nombres, ordre et négation. Si une phrase échoue, la réponse générée n'est pas présentée comme justifiée.
- Pour une question chiffrée simple, un repli peut citer un unique libellé explicite du passage. Les libellés ambigus sont rejetés. Si une référence d'équipement est détectée, elle doit apparaître dans le passage ou son nom de document.
- La résolution suit la chaîne récente de relances jusqu'au dernier sujet explicite. Le contexte envoyé au modèle est limité à ce sujet. Le prompt privilégie la question actuelle et les libellés exacts.
- Une exception de génération donne une réponse d'indisponibilité avec incertitude élevée et sans citation.
- L'ordre des citations du test de reranking suit maintenant l'ordre des affirmations. L'ordre des passages dans le prompt reste vérifié.

## Résultats automatisés

Les neuf premiers tests ciblés ont révélé six échecs et une exception avant correction. La suite finale a exécuté 50 tests avec succès, dont 13 tests ciblés ajoutés. Les tests ciblés et les tests API isolés utilisent des passages et modèles simulés. Ils couvrent les mots communs trompeurs, les affirmations multiples, les nombres échangés, la négation, les citations distinctes, les sujets successifs, les pronoms, l'absence d'historique et l'erreur de génération. Ils couvrent aussi le repli extractif et ses refus.

Commande exécutée dans l'environnement virtuel avec les variables hors ligne activées et l'écriture de bytecode désactivée.

```powershell
$env:HF_HUB_OFFLINE="1"; $env:TRANSFORMERS_OFFLINE="1"
.\venv\Scripts\python.exe -B -X "pycache_prefix=$env:TEMP\maintidoc_l14_no_cache" -m unittest -q test_validation_l1_4 test_document_text test_photo_analysis test_rerank_integration test_multimodal_search test_multimodal_integration
```

Le cache Python existant a produit une erreur de lecture de bytecode. Le préfixe de cache temporaire avec `-B` a permis d'exécuter la suite sans modifier ce cache. Un premier démarrage réel a aussi rencontré une erreur d'import du modèle BGE-M3. Une nouvelle tentative a abouti.

## API avec services réels

Les appels utilisent FastAPI TestClient, PostgreSQL en lecture seule, les modèles locaux et Ollama. L'initialisation automatique des tables PGVector a été désactivée pour les essais. Aucun index ni document n'a été modifié.

| Essai | Résultat observé |
|---|---|
| Changement de sujet, puis « Quelle est sa puissance moteur ? » | Avant le repli, abstention malgré le libellé présent. Après correction finale, « Puissance du moteur : 30 kW. », `manuel_compresseur_c310.pdf` page 1, HTTP 200 en 24,6 s. |
| Reformulation « Combien de kilowatts consomme le moteur du compresseur C-310 ? » | HTTP 200, abstention en 18,5 s avec le filtrage strict avant le dernier repli. Le résultat sur cette formulation n'a pas été retesté après le dernier changement. La consommation et la puissance indiquée peuvent désigner des grandeurs différentes. |

Les six scénarios précédemment réussis n'ont pas été rejoués en totalité. Aucun nouveau test interactif Streamlit n'a été réalisé. Les tests API simulés ne prouvent pas le fonctionnement des services réels.

Le script existant `test_structured.py` a également donné 19/19 contrôles réussis, avec recherche BGE-M3 et PostgreSQL réels en lecture seule pour la calibration. Les autres contrôles du script utilisent des valeurs synthétiques. Il a été exécuté via `runpy` avec l'initialisation PGVector désactivée.

## Limites et suites

- L'ordre des mots et les nombres ne prouvent pas le lien logique entre une affirmation et une source. Les citations peuvent encore être erronées dans des formulations complexes, notamment avec plusieurs valeurs ou entités.
- La vérification stricte peut rejeter une paraphrase correcte. Le repli exige un libellé chiffré unique et ne couvre pas les questions qualitatives ou multi-volets.
- La résolution des pronoms reste heuristique. Les conversations longues et les références ambiguës nécessitent une évaluation plus large sur plusieurs documents.
- Le routage et les délais dépendent des services locaux. Une campagne annotée sur les affirmations, citations et changements de sujet reste nécessaire avant un verdict CONFORME.

Aucune intervention L1.5, migration, réindexation, installation ou téléchargement n'a été entrepris.
