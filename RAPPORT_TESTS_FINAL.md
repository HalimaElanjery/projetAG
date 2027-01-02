# Rapport consolidé des tests — MAINTiDOC

## Exécution de cette intervention

Commande tentée depuis `D:\projetAG` :

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
.\venv\Scripts\python.exe -B -m unittest -v test_document_text test_photo_analysis test_photo_api test_multimodal_search test_multimodal_integration test_rerank_integration test_l2_pipeline test_workflow
```

**Résultat : aucun test lancé.** Windows a refusé la création du processus Python (`Accès refusé`, code de sortie 101). Les tests ajoutés dans cette intervention — description manuelle, extraction vectorielle et erreur API générique — sont donc non vérifiés.

Après cette tentative, la surface MCP a été réduite pour ne plus exposer l'émission d'un jeton à l'agent. Le test MCP correspondant a été ajusté, mais ce changement n'a pas pu être exécuté non plus.

Autres vérifications :

| Vérification | Résultat |
|---|---|
| `git diff --check` | Réussi, aucune erreur d’espacement détectée dans les modifications suivies par Git. |
| TCP `localhost:5432` | Échec depuis cette session; PGVector non joignable. |
| TCP `localhost:11434` | Échec depuis cette session; Ollama non joignable. |
| Syntaxe Python / imports | Non vérifiés par exécution, Python inaccessible. |

## Nouvelle tentative après correction MCP et commande de démarrage

La commande étendue a inclus `test_mcp` et `test_workflow`; elle n'a pas lancé Python (code 101, `Accès refusé`). `pip check` a échoué au même stade, donc l'état des dépendances n'est pas vérifié. Les interpréteurs système 3.11, 3.12 et 3.13 présents sous le profil utilisateur ont également été refusés. `uv` est présent, mais sa découverte d'interpréteur a été bloquée par l'accès refusé à son répertoire utilisateur de Python.

Les commandes de contrôle non destructives pour Docker Compose et `ollama list` ont elles aussi été refusées au démarrage des exécutables. Les ports PostgreSQL 5432 et Ollama 11434 ont répondu injoignables depuis cette session. Ce résultat ne prouve pas que ces services sont absents de Windows; ils ne sont pas accessibles depuis cet environnement d'exécution.

La vérification Git `git -c safe.directory=D:/projetAG diff --check` a réussi après les changements, avec uniquement l'avertissement de fins de ligne de `README.md`.

## Preuves antérieures documentées

Les rapports précédents consignent une suite de 56 tests fonctionnels réussis, `test_mcp.py` à 12/12, `test_workflow.py` à 22/22 et `rapport_maintenance.txt` à 31/31. Ces résultats sont historiques et n’ont pas été reproduits dans cette intervention.

Les tests multimodaux incluent des vérifications déterministes de dimensions, RRF, doublons, repli et raccordements simulés. Ils ne prouvent pas la qualité de recherche sur le PGVector courant. Les appels VLM réels rapportés ont renvoyé des listes d’observations vides sur certaines images.

## Commande de reprise

Depuis un PowerShell où le venv peut être lancé, reprendre les tests ciblés :

```powershell
Set-Location D:\projetAG
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"
.\venv\Scripts\python.exe -B -m unittest -v test_document_text test_photo_analysis test_photo_api test_multimodal_search test_multimodal_integration test_rerank_integration test_l2_pipeline test_validation_l1_4
```

Les contrôles PGVector/Ollama et les parcours interactifs Streamlit doivent ensuite être testés séparément lorsque les services sont accessibles. Aucun résultat de ces vérifications n’est affirmé ici.
