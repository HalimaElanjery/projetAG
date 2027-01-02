# MAINTiDOC — Audit automatisé de l’étape 1

## Périmètre et preuves

Rapports consultés — `AUDIT_GLOBAL_MAINTIDOC.md`, `RAPPORT_FINAL_ETAPE_1.md`, `RAPPORT_VALIDATION_FINALE_ETAPE_1.md`. Lecture complémentaire de `README.md`, `document_text.py` et `docker-compose.yml`.

Seul ce rapport a été ajouté au projet. Les essais applicatifs ont utilisé PostgreSQL en lecture seule, la création automatique des tables désactivée, les modèles locaux et le reranking désactivé. Aucun téléchargement, changement de configuration persistante, réindexation, migration ou redémarrage n’a été effectué.

## L1.1 — Documentation et architecture

**CONFORME** dans le périmètre documentaire. Le README décrit les composants, les flux, les modèles, les commandes de lancement et l’écart Qdrant/PGVector. Les trois rapports précédents ont été consultés. Les essais fonctionnels ci-dessous confirment le parcours textuel décrit. Le déploiement complet de tous les modules n’a pas été vérifié. Aucune action documentaire bloquante identifiée.

## L1.2 — Ingestion et OCR

**PARTIEL**. `document_text.page_text` utilise le texte natif en priorité et tente PyMuPDF OCR sur une page avec images sans texte. La langue par défaut est `eng`. Les tests documentaires vérifient extraction, découpage, métadonnées et comportement OCR simulé.

`Get-Command tesseract`, `shutil.which("tesseract")` et `pymupdf.get_tessdata()` n’ont pas trouvé Tesseract ou ses données. PyMuPDF indique « No tessdata specified and Tesseract is not installed ». Les langues `fra` et `eng` ne peuvent pas être confirmées. L’essai OCR sur PDF scanné n’a pas été répété, le moteur étant indisponible. Aucune installation n’a été faite.

Action restante — disposer d’une installation locale autorisée et des données linguistiques, puis vérifier l’extraction d’un PDF scanné de test et ses métadonnées hors index réel.

## L1.3 — Index vectoriel

**PARTIEL**. PostgreSQL 16.16 et l’extension vector 0.8.7 répondent. La transaction utilisée était en lecture seule. Les requêtes sur les deux tables ont donné les résultats suivants.

| Table | Lignes | Dimensions min/max | Source présente | Page présente | Version présente |
|---|---:|---|---:|---:|---:|
| `data_text_chunks` | 43 | 1024 / 1024 | 43 | 43 | 12 |
| `data_images_clip` | 5 | 512 / 512 | 5 | 5 | 0 |

Le premier comptage a échoué car `metadata_` est de type JSON. Une seconde requête avec conversion JSONB a réussi. Les versions historiques sont incomplètes.

`docker inspect projetag-db-1` et `docker volume inspect projetag_pgdata` confirment le montage du volume local `projetag_pgdata` sur `/var/lib/postgresql/data`. PostgreSQL indique ce même répertoire. La persistance est configurée et le montage observé. La conservation après redémarrage reste non testée.

Le cahier des charges demande Qdrant, absent du parcours observé. PGVector reste en place. Action restante — faire arbitrer l’écart de moteur et les métadonnées historiques. Tout essai après redémarrage ou migration exige une autorisation distincte.

## L1.4 — API et RAG

**PARTIEL**. Le client ASGI FastAPI a exécuté les routes avec BGE-M3, PGVector et Ollama locaux pour la question P-200. Aucun serveur HTTP indépendant n’a été lancé.

| Essai | Résultat |
|---|---|
| `GET /health` | 200, `{"status":"ok"}`. Ne vérifie pas à lui seul les dépendances. |
| `POST /ask` sur le débit P-200 | 200, 40 m³/h, `manuel_pompe_p200.pdf` pages 1 et 2. Les deux références existent en base. Le PDF a deux pages et la page 1 contient le débit. |
| `POST /ask` sur la capitale du royaume fictif ZYX-9999 | 200, « Les passages retrouvés ne suffisent pas pour répondre avec une référence documentaire. », aucune citation, incertitude élevée. |

Ces références ne sont pas inventées dans cet essai. La présence d’une référence en base ne garantit pas que chaque affirmation est étayée. Le rapport précédent a observé « Information absente. » avec une citation lors d’un autre essai. Action restante — vérifier plus largement les abstentions et l’appui documentaire avant de conclure à une conformité générale.

## L1.5 — Streamlit

**PARTIEL**. AppTest a exécuté `app.py` sans exception au démarrage. Une question réelle sur P-200 a produit la réponse de 40 m³/h et les badges du manuel pages 1 et 2. Une exception simulée de `ask_full` a produit un message d’erreur dans la conversation.

Le banc de test a vérifié les éléments Streamlit générés, sans session interactive dans un navigateur. Action restante — confirmer le rendu et les interactions visuelles dans un navigateur si une validation interactive est exigée. Aucun ticket ni téléversement n’a été déclenché.

## L1.6 — Tests et validation des accès

**PARTIEL**. `pip check` a réussi. L’analyse syntaxique des 28 fichiers Python à la racine n’a signalé aucune erreur. Les imports utilisés par les essais API et Streamlit ont réussi. Les 28 tests fonctionnels hors ligne de la commande du README ont réussi, avec des services et modèles simulés pour les tests concernés.

**Contrôle d’accès documentaire — NON VÉRIFIÉ.** L’identification des permissions, le filtrage vectoriel, l’exclusion des documents interdits et les fuites par citation n’ont pas été évalués. Aucun test d’accès n’a été créé ou exécuté. Les essais fonctionnels ne constituent aucune preuve de conformité des accès.

## Commandes et méthode

Commandes exécutées depuis `D:\\projetAG` avec `venv\\Scripts\\python.exe -B`. Les scripts de lecture et les appels AppTest/ASGI ont été transmis à Python par l’entrée standard, sans création de script dans le dépôt.

```powershell
.\venv\Scripts\python.exe -B -m pip check
.\venv\Scripts\python.exe -B -m unittest -q test_document_text
.\venv\Scripts\python.exe -B -m unittest -q test_document_text test_photo_analysis test_rerank_integration test_multimodal_search test_multimodal_integration
Get-Command tesseract -ErrorAction SilentlyContinue
docker inspect projetag-db-1 --format '{{json .Mounts}}'
docker volume inspect projetag_pgdata --format '{{.Name}} {{.Driver}}'
```

Variables limitées aux processus de test — `PYTHONDONTWRITEBYTECODE=1`, `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `PGOPTIONS=-c default_transaction_read_only=on`. Les essais applicatifs ont aussi utilisé `RERANK_ENABLED=0` et `perform_setup=False`. L’analyse syntaxique a utilisé `ast.parse`. Les lectures SQL ont interrogé `vector_dims(embedding)`, les champs `source`, `page`, `version` de `metadata_`, et les paramètres de stockage. Les réponses ont été obtenues via `TestClient` et `AppTest`.

## Verdict

**Étape 1 non terminée selon l’ensemble du cahier des charges.** Le parcours textuel réel fonctionne sur l’exemple testé. L’OCR réel, l’écart Qdrant, la validation des accès et le rendu interactif restent ouverts. La persistance est observée par montage sans essai de redémarrage. Aucune correction et aucune étape 2 n’ont été engagées.
