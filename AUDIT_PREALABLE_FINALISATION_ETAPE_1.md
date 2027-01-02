# MAINTiDOC — Audit préalable de l’étape 1

## Périmètre et méthode

Inspection fonctionnelle du dépôt, de sa documentation et des résultats antérieurs. Seul ce nouveau rapport est créé. Aucun fichier source, rapport existant, paramètre, document, index ou volume n’a été modifié. Aucun service n’a été redémarré, aucun modèle téléchargé et aucune installation effectuée.

Les contrôles de permissions et de protections restent **NON VÉRIFIÉS**. Ils n’ont pas fait l’objet d’une analyse ni de tests pendant cette mission. Les preuves fonctionnelles ne permettent pas de conclure sur ce volet.

Les observations en base proviennent de transactions en lecture seule. Les essais unitaires ci-dessous sont fonctionnels, hors ligne et utilisent des services simulés lorsque nécessaire. Les essais réels Chrome cités proviennent du rapport de finalisation précédent et n’ont pas été répétés ici.

## Inventaire et état de travail

| Ensemble | Éléments existants |
|---|---|
| Ingestion | ingest.py, ingest_all.py, document_text.py, catalogue et PDF dans data/docs, figures dans data/images, cache de descriptions. |
| Stockage et recherche | common.py, agent.py, multimodal_search.py, rerank.py, PostgreSQL/PGVector et manifeste Docker Compose. |
| Interfaces | api.py, schemas.py, app.py, configuration visuelle .streamlit/config.toml. |
| Autres composants conservés | Modules photo, maintenance, MCP et workflow. Scripts d’évaluation et jeux JSON présents à la racine. |
| Documentation et tests | README.md, rapports d’audit et de finalisation, tests documentaires, structurés, multimodaux, reranking, photo et maintenance. |
| Environnement | requirements.txt et venv. Les dépendances installées, .git et caches de compilation ne sont pas détaillés fichier par fichier. |

L’état Git observé contient des modifications préexistantes de README.md, agent.py, app.py, common.py, ingest.py, rerank.py et schemas.py. Plusieurs rapports et modules sont non suivis, notamment document_text.py, multimodal_search.py et leurs tests. Aucun commit n’a été créé.

## L1.2 — Ingestion documentaire

| Fonctionnalité | Fichier / module existant | État constaté | Preuve | Action nécessaire |
|---|---|---|---|---|
| Extraction PDF et découpage | ingest.py, document_text.page_text et page_nodes | EXISTANT ET FONCTIONNEL | Tests PyMuPDF en mémoire et métadonnées réussis ; découpage 512/64. | Conserver. |
| OCR local | document_text.page_text | PARTIELLEMENT IMPLÉMENTÉ | OCR tenté sur page avec images sans texte ; test simulé réussi. Tesseract et tessdata introuvables ici. | Après autorisation d’installation, vérifier fra et eng sur un PDF scanné hors index. |
| Langue | OCR_LANGUAGE dans document_text.py | PARTIELLEMENT IMPLÉMENTÉ | Langue configurée, eng par défaut. Aucune détection automatique identifiée. | Déterminer si une langue configurée suffit ; compléter seulement si la détection est exigée. |
| Métadonnées et versions | ingest.py, page_nodes | EXISTANT ET FONCTIONNEL | Source, page, version et famille ajoutées aux nouveaux nœuds. Seulement 12 passages sur 43 ont une version en base. | Conserver les nouvelles métadonnées ; décider séparément du traitement des données historiques. |
| Doublons et erreurs | document_exists, ingest | EXISTANT MAIS À CORRIGER | Détection nom/version, test simulé d’un document déjà présent. Une ingestion interrompue peut laisser une version partielle ; pas de coordination entre ingestions simultanées. | Étudier la gestion des interruptions et les tests sur données isolées avant toute modification. |

## L1.3 — Indexation

| Fonctionnalité | Fichier / module existant | État constaté | Preuve | Action nécessaire |
|---|---|---|---|---|
| Index textuel et images | common.py, ingest.py | EXISTANT ET FONCTIONNEL | Lecture réelle de data_text_chunks, 43 vecteurs de dimension 1024, et data_images_clip, 5 vecteurs de dimension 512. | Conserver PGVector et les index. |
| Métadonnées | PostgreSQL | PARTIELLEMENT IMPLÉMENTÉ | Source et page présentes sur 43/43 et 5/5 lignes. Version présente sur 12/43 et 0/5. | Examiner les versions historiques sans les modifier automatiquement. |
| Persistance | docker-compose.yml | EXISTANT ET FONCTIONNEL | Volume projetag_pgdata monté sur /var/lib/postgresql/data, également déclaré par PostgreSQL. | Persistance après redémarrage NON VÉRIFIÉE ; aucun redémarrage autorisé. |
| Qdrant | README.md, docker-compose.yml, common.py | ABSENT | PGVector est utilisé ; aucune intégration Qdrant identifiée dans les modules Python examinés. | Faire arbitrer le choix du moteur. Une migration éventuelle exige une autorisation distincte. |
| Recherche et indexation | agent.py, ingest.py, tests documentaires | EXISTANT ET FONCTIONNEL | Recherche réelle P-200 et tests simulés documentés précédemment. Aucune réindexation pendant cet audit. | Conserver les parcours existants. |

## L1.4 — API et RAG

| Fonctionnalité | Fichier / module existant | État constaté | Preuve | Action nécessaire |
|---|---|---|---|---|
| Routes et réponse structurée | api.health, api.ask, schemas.py | EXISTANT ET FONCTIONNEL | Tests API simulés réussis ; précédents appels réels /health et /ask à 200. | Conserver le contrat. |
| Recherche, fusion, reranking | agent.retrieve, multimodal_search.fuse_ranked, rerank.rerank_with_fallback | EXISTANT ET FONCTIONNEL | 30 tests fonctionnels hors ligne réussis ; essais textuels réels précédents. RRF pour les figures et reranking réutilisés. | Conserver le pipeline partagé. Qualité réelle multimodale non revalidée ici. |
| Citations | agent._citations, _fmt | EXISTANT MAIS À CORRIGER | Les références proviennent des métadonnées. Chrome a affiché les pages 1 et 2 pour 40 m³/h et 6 bar ; seule la page 1 confirme ces valeurs. | Étudier la sélection des références pertinentes à partir des passages utilisés, avec tests ciblés. |
| Abstention et incertitude | agent._is_abstention, ask_structured | PARTIELLEMENT IMPLÉMENTÉ | Tests simulés des réponses vides et abstentions réussis. Question hors corpus précédemment refusée sans citation. Les seuils et marqueurs restent heuristiques. | Étendre les cas documentaires de validation. |
| Historique et relances | agent._agent_pairs, _retrieve_candidates, ask_structured | EXISTANT MAIS À CORRIGER | « Peux-tu détailler ? » a demandé une précision en session neuve. Avec historique, la génération est restée en cours plusieurs minutes. | Traiter les relances imprécises avec historique dans le parcours existant et mesurer leur durée. |
| Délais et erreurs | agent.py, api.ask | PARTIELLEMENT IMPLÉMENTÉ | L’appel agent.invoke et la génération llm.invoke sont synchrones. Aucun délai explicite n’est fixé à ces appels dans le code examiné. L’API renvoie une erreur en cas d’exception. | Mesurer les étapes avant de fixer des limites adaptées. La cause précise du blocage n’a pas été établie. |

## L1.5 — Streamlit

| Fonctionnalité | Fichier / module existant | État constaté | Preuve | Action nécessaire |
|---|---|---|---|---|
| Accueil, questions et session | app.py, st.chat_input, session_state.hist | EXISTANT ET FONCTIONNEL | AppTest et Chrome réussis sur les questions P-200. Compteurs 43/5 visibles. | Conserver l’interface. |
| Réponses et citations | app.show | EXISTANT MAIS À CORRIGER | Badges document/page visibles dans Chrome. Une page supplémentaire peu pertinente a été affichée. | Corriger la sélection en amont dans agent.py ; conserver le rendu. |
| Erreurs et chargement | app.py, ask_full | PARTIELLEMENT IMPLÉMENTÉ | Indicateur de génération visible. Exception simulée affichée lors d’un essai antérieur. Relance avec historique prolongée. | Afficher les délais et résultats du traitement borné après validation du comportement côté agent. |
| Téléversement PDF | app.py, ingest.ingest | PARTIELLEMENT IMPLÉMENTÉ | Formulaire présent et relié à l’ingestion dans le code. Téléversement réel NON VÉRIFIÉ ici car il écrit des données. | Conserver ; tester seulement dans un environnement isolé autorisé. |

## L1.6 — Tests et contrôles

| Fonctionnalité | Fichier / module existant | État constaté | Preuve | Action nécessaire |
|---|---|---|---|---|
| Tests documentaires et API | test_document_text.py | EXISTANT ET FONCTIONNEL | Extraction, découpage, OCR simulé, doublon simulé, abstention, API simulée et citations testés. | Ajouter des régressions ciblées sur les citations et relances. |
| Régression fonctionnelle | test_photo_analysis.py, test_rerank_integration.py, test_multimodal_search.py, test_multimodal_integration.py | EXISTANT ET FONCTIONNEL | Suite hors ligne de 30 tests réussie pendant cet audit. | Conserver et rejouer après corrections autorisées. |
| Contrôles d’accès et protections | NON VÉRIFIÉ | NON VÉRIFIÉ | Aucun examen ni test de sécurité effectué. | Une validation indépendante reste nécessaire. |
| Couverture réelle | RAPPORT_FINAL_COMPLETION_ETAPE_1.md, captures_validation_etape_1 | PARTIELLEMENT IMPLÉMENTÉ | Essais manuels documentés sur deux valeurs P-200, une abstention et une clarification. | Élargir les cas fonctionnels et vérifier les relances après correction. |

## Preuves et commandes de cet audit

- Inventaire PowerShell, lecture des fichiers fonctionnels, README, rapport final précédent et configuration Compose.
- git status --short a révélé les changements préexistants.
- Python local avec -B, mode hors ligne et PGOPTIONS en lecture seule.
- pip check a retourné « No broken requirements found ».
- unittest -q test_document_text test_photo_analysis test_rerank_integration test_multimodal_search test_multimodal_integration a réussi 30 tests. Les avertissements de repli correspondent aux simulations attendues.
- shutil.which de Tesseract a renvoyé None. PyMuPDF a indiqué « No tessdata specified and Tesseract is not installed ».
- Requêtes SELECT sur les effectifs, vector_dims et métadonnées source/page/version. Extension vector 0.8.7 et transaction en lecture seule.
- docker inspect projetag-db-1 a confirmé le volume monté.
- Les captures antérieures sont reponses_p200.png et clarification.png dans captures_validation_etape_1.

## Fonctionnalités à conserver et doublons

Le pipeline de réponse est partagé par FastAPI et Streamlit via ask_structured et ask_full. Les deux interfaces sont distinctes et réutilisent le même agent. Les recherches textuelle et visuelle, la fusion RRF et le reranking ont des responsabilités différentes. Aucun second pipeline RAG à créer n’a été identifié.

La vérification de doublon d’ingestion porte sur le nom et la version. Elle ne prouve pas que deux fichiers de noms différents sont distincts. Les images présentes sous plusieurs noms ne sont pas nécessairement des doublons de contenu. Aucun nettoyage n’a été effectué.

## Dépendances et autorisations

Les dépendances Python nécessaires aux tests exécutés sont présentes. Tesseract et les données fra/eng sont nécessaires à la validation OCR réelle. Leur installation nécessite une autorisation. Aucune dépendance supplémentaire n’est identifiée comme nécessaire pour les corrections fonctionnelles de citations et de relances.

Le choix PGVector/Qdrant relève d’un arbitrage du cahier des charges. Migration, réindexation, modification de données historiques et redémarrage restent soumis à autorisation. Aucun de ces actes n’a été effectué.

## Synthèse des livrables

| Livrable | État réel actuel | Travail restant | Priorité |
|---|---|---|---|
| L1.2 | Extraction et métadonnées en place, OCR réel bloqué | Valider Tesseract et ses langues après autorisation | Moyenne |
| L1.3 | PGVector opérationnel, versions incomplètes, écart Qdrant | Arbitrer le moteur et le traitement des versions | Moyenne |
| L1.4 | RAG fonctionnel sur les exemples, citations supplémentaires et relances longues | Corriger la sélection des citations et borner les relances | Haute |
| L1.5 | Interface existante et testée sur les exemples | Vérifier le rendu des comportements corrigés | Haute |
| L1.6 | 30 tests fonctionnels réussis, contrôles NON VÉRIFIÉS | Étendre les tests fonctionnels et obtenir une validation indépendante du volet non évalué | Haute |

## Ordre proposé après validation

1. L1.4 — compléter les tests fonctionnels dans test_document_text.py, puis ajuster agent.py pour les citations et les relances. Réutiliser le pipeline actuel et mesurer les délais.
2. L1.5 — vérifier les changements dans app.py uniquement si le rendu ou les messages le nécessitent. Rejouer AppTest et les scénarios Chrome.
3. L1.6 — rejouer la suite fonctionnelle et consigner séparément les éléments non vérifiés.
4. L1.2 — après autorisation d’installation de Tesseract, vérifier document_text.py sur un PDF de test hors index.
5. L1.3 — faire arbitrer Qdrant et les versions historiques. Préparer un plan distinct si une migration est autorisée.

**Arrêt de mission.** Aucun correctif n’a été appliqué. L’étape 1 reste partielle. L’étape 2 n’a pas été engagée.
