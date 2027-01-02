# MAINTiDOC — Audit global du cahier des charges

## Périmètre et limites

Inspection fonctionnelle du dépôt et des rapports disponibles. Seul ce rapport a été créé. Aucun modèle téléchargé, aucun entraînement, aucune migration ni écriture en base. Les services réels n’ont pas été lancés.

Les aspects de cybersécurité n’ont pas été évalués. Les conclusions concernant les contrôles d’accès, les secrets, les injections de prompt et les protections des fichiers restent NON VÉRIFIÉES. Ce rapport ne constitue pas une validation de sécurité.

**Lecture des statuts** — CONFORME exige une implémentation et des preuves suffisantes dans le périmètre évalué. PARTIEL indique un élément réalisé et un manque identifié. NON CONFORME indique une exigence absente ou non satisfaite. NON VÉRIFIÉ indique une preuve insuffisante. Les résultats historiques ne sont pas assimilés à une exécution actuelle.

## A. Synthèse exécutive

Le socle documentaire et la recherche multimodale sont largement implémentés. Les tests simulés de recherche, fusion, reranking et analyse photo passent. Le parcours photo reste interne. Le fine-tuning et le bot de messagerie ne sont pas identifiés. Le workflow de tickets est présent, avec des rapports historiques de démonstration.

Les principaux blocages sont l’adaptation du reranker, la réception de photographies par une interface, le bot et le déploiement intégré. La persistance, les modèles servis et le scénario complet restent à vérifier en conditions réelles.

## B. Architecture présente

| Ensemble | Composants et flux |
|---|---|
| Ingestion | `ingest.py:80` lit les PDF avec LlamaIndex/PyMuPDF, découpe le texte, extrait tableaux et images. `describe_image():50` appelle Qwen via Ollama et réutilise le cache. |
| Index | `common.py` configure BGE-M3 à 1 024 dimensions et CLIP à 512. PostgreSQL/PGVector héberge `text_chunks` et `images_clip`. `docker-compose.yml` décrit un service PostgreSQL et un volume. |
| Recherche | `agent.py:88–192` recherche texte et figures, fusionne les rangs avec `multimodal_search.py` et applique `rerank.py` avant le contexte final. Le texte CLIP multilingue est conditionné au cache local. |
| Génération | `agent.py:258` construit la réponse Ollama, les citations et l’incertitude. `schemas.py` définit les sorties Pydantic. |
| Interfaces | `app.py` fournit questions et onglet de ticket. `api.py:26–41` expose `/health`, `/ask` et `/image`. Aucun endpoint photo identifié. |
| Photo | `photo_analysis.py:10` et `agent.py:333` traitent une image PIL en mémoire, observent, recherchent, fusionnent, réordonnent et produisent `PhotoAnswer` ou une clarification. Aucun formulaire utilisateur photo identifié. |
| Tickets | `workflow.py:93–182` organise identification, historique, documents, brouillon, approbation et création. `mcp_client.py`, `mcp_server.py` et `maintenance_core.py` assurent les échanges et la persistance de maintenance. |
| Évaluation | `eval_retrieval.py:22–55, 71–131` calcule nDCG@5 et MRR@10. Les jeux et rapports conservés couvrent deux configurations. |

La présence d’une configuration ne confirme pas l’état du service. Les dimensions effectives en base, la disponibilité des modèles Ollama et le déploiement courant restent non vérifiés.

## C. Livrables

### Étape 1

| Réf. | Exigence | Fichiers | État réel | Tests et preuves | Manque | Statut |
|---|---|---|---|---|---|---|
| L1.1 | Cadrage et architecture | `README.md`, `AUDIT_ETAPE_2.md` | Architecture de base décrite | Lecture documentaire | README incomplet pour les étapes récentes | PARTIEL |
| L1.2 | Ingestion | `ingest.py:80`, `ingest_all.py`, `gen_docs.py` | Extraction, découpage, pages et versions | Code et catalogue présents | OCR local non identifié ; exécution actuelle non vérifiée | PARTIEL |
| L1.3 | Index Qdrant et métadonnées | `common.py`, `docker-compose.yml`, `ingest.py` | PGVector déclaré à la place de Qdrant | Dimensions déclarées, volume défini | Qdrant absent ; contenu réel non vérifié ; droits non évalués | PARTIEL |
| L1.4 | API et RAG | `api.py:26–41`, `agent.py:183,258` | API et génération structurée implémentées | Tests simulés de recherche et de citations | Appel API avec services réels non vérifié | PARTIEL |
| L1.5 | Streamlit | `app.py:139` et saisie en fin de fichier | Conversation et références affichées par le code | Parcours statique | Session Streamlit actuelle non vérifiée | NON VÉRIFIÉ |
| L1.6 | Rapport de tests | `test_structured.py`, `test_access.py`, `rapport_structure.txt`, `rapport_acces.txt` | Tests et rapports présents | Tests simulés de cette session ; rapports historiques | Validation d’accès hors périmètre ; tests documentaires réels non reproduits | NON VÉRIFIÉ |

### Étape 2

| Réf. | Exigence | Fichiers | État réel | Tests et preuves | Manque | Statut |
|---|---|---|---|---|---|---|
| L2.1 | VLM | `ingest.py:50`, `photo_analysis.py:10` | Qwen configuré via Ollama, cache pour les figures PDF | VLM simulé testé | Disponibilité et qualité réelles non vérifiées | NON VÉRIFIÉ |
| L2.2 | RAG multimodal | `common.py`, `agent.py:88–192`, `multimodal_search.py`, `rerank.py` | BGE, CLIP, RRF et reranking raccordés | 23 tests fonctionnels simulés réussis | Recherche réelle PGVector et CLIP multilingue non vérifiées | PARTIEL |
| L2.3 | Données d’adaptation | `eval_set.json`, `eval_set_hard.json` | 35 et 30 questions d’évaluation | Comptage des fichiers | Aucun jeu dédié de 800 à 1 500 exemples identifié | NON CONFORME |
| L2.4 | Reranker adapté | `rerank.py:10–55` | Cross-encoder initial configurable | Rapport d’essai réel historique sur trois passages | Aucun poids adapté ni version d’entraînement identifiés | NON CONFORME |
| L2.5 | Rapport comparatif | `eval_retrieval.py:45–55`, `rapport_eval_*.txt` | Deux configurations enregistrées | Métriques historiques sur 35 et 30 questions | Troisième configuration et reproductibilité complète absentes | PARTIEL |
| L2.6 | Texte et photographie | `agent.py:333`, `photo_analysis.py`, `schemas.py:36–47` | Fonction interne et sortie structurée | Cinq tests photo simulés réussis | Aucun téléversement Streamlit/FastAPI ; validation de fichiers non évaluée | PARTIEL |

Les rapports avec filtre par famille indiquent nDCG@5 / MRR@10 de 0,981 / 0,979 sans reranker et 0,989 / 0,986 avec le modèle initial sur 35 questions. Sur 30 questions difficiles, les valeurs sont 0,946 / 0,928 et 0,884 / 0,860. Ce sont des résultats enregistrés, non reproduits ici. `eval_retrieval.py:22–42` recalcule les candidats à chaque exécution. L’identité des index et modèles entre essais n’est pas établie.

Les jeux contiennent 31 et 30 entrées marquées `verifie` respectivement. Ce marqueur ne prouve pas une annotation indépendante. L’absence de données d’entraînement identifiées empêche d’évaluer une séparation entraînement/test. La qualité multilingue réelle et la significativité des écarts restent NON VÉRIFIÉES.

### Étape 3

| Réf. | Exigence | Fichiers | État réel | Tests et preuves | Manque | Statut |
|---|---|---|---|---|---|---|
| L3.1 | Workflow LangGraph | `workflow.py:93–182`, `TicketWorkflow:187` | Graphe et reprise présents | `rapport_workflow.txt` historique | Exécution actuelle non reproduite | NON VÉRIFIÉ |
| L3.2 | Serveur MCP | `mcp_server.py:33–52`, `maintenance_core.py:178–235` | Outils d’historique, tickets et création déclarés | `rapport_mcp.txt` historique | Serveur réel non relancé | NON VÉRIFIÉ |
| L3.3 | Client MCP | `mcp_client.py:28–74` | Client et appels d’outils implémentés | `test_mcp.py` et rapport existants | Échange actuel non reproduit | NON VÉRIFIÉ |
| L3.4 | Brouillon | `workflow.py:57,126` | Brouillon déterministe à partir du contexte | Rapport de workflow historique | Résultat actuel non reproduit | NON VÉRIFIÉ |
| L3.5 | Approbation humaine | `workflow.py:143–182,203`, `app.py` onglet ticket | Pause et décision humaine prévues | Rapport historique | Contrôles de sécurité hors évaluation | NON VÉRIFIÉ |
| L3.6 | Démonstration complète | `app.py`, `workflow.py:197–212` | Interface de préparation et décision présente | Rapport historique de workflow | Démonstration actuelle de bout en bout non reproduite | NON VÉRIFIÉ |

### Étape 4

| Réf. | Exigence | Fichiers | État réel | Tests et preuves | Manque | Statut |
|---|---|---|---|---|---|---|
| L4.1 | Bot Telegram ou Discord | Aucun module identifié | Bot absent du dépôt inspecté | Inventaire des fichiers | Bot et commandes de messagerie | NON CONFORME |
| L4.2 | Backend et identités | `api.py`, `workflow.py`, `maintenance_core.py` | Backend fonctionnel partiel | API et workflow présents | Intégration messagerie absente ; identités non évaluées | NON VÉRIFIÉ |
| L4.3 | Compose et installation | `docker-compose.yml`, `README.md` | Service DB et volume déclarés | Lecture du manifeste | Déploiement des autres services non décrit dans Compose | PARTIEL |
| L4.4 | Tests intégration et sécurité | `test_mcp.py`, `test_workflow.py`, `test_photo_analysis.py` | Suites présentes | 23 tests fonctionnels simulés exécutés | Couverture de sécurité non évaluée ; services complets non testés | NON VÉRIFIÉ |
| L4.5 | Évaluation et performances | `eval_retrieval.py`, `eval_set*.json`, `rapport_eval_*.txt` | 65 questions d’évaluation réparties en deux jeux | Métriques de recherche historiques | Environ 150 scénarios intégrés et mesures de latence/ressources non identifiés | PARTIEL |
| L4.6 | Documentation | `README.md`, `RAPPORT_*.md` | Installation et rapports de phases présents | Lecture documentaire | Guide utilisateur et déploiement intégré incomplets | PARTIEL |
| L4.7 | Démonstration finale | `app.py`, `workflow.py`, `api.py` | Tickets et RAG présents | Aucun essai complet exécuté | Bot et parcours photo utilisateur absents | NON CONFORME |

## D. Analyse des tests

| Catégorie | Résultat |
|---|---|
| Unitaires fonctionnels | Fusion, dimensions, reranking et repli testés dans la suite exécutée. |
| Intégration simulée | Raccordement agent, citations, observation photo et clarification testés avec des moteurs simulés. |
| Exécution actuelle | `python -B -m unittest -q test_photo_analysis test_rerank_integration test_multimodal_search test_multimodal_integration` a réussi 23 tests, en mode hors ligne. |
| Services réels | Aucun appel PGVector, Ollama ou MCP exécuté pendant cet audit. Le rapport d’intégration du reranker décrit un ancien essai local, non reproduit. |
| Non exécutés | Suites de maintenance et workflow susceptibles de créer des données temporaires, tests d’accès, évaluation sur corpus réel et interface complète. |

Les commandes de cette section ont été lancées avec `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1` et `PYTHONDONTWRITEBYTECODE=1`. Les avertissements de repli dans la sortie correspondent aux échecs simulés attendus.

## E. Écarts et importance

| Importance | Écart |
|---|---|
| Élevée | Fine-tuning et dataset d’adaptation absents. |
| Élevée | Photographie utilisateur non exposée dans les interfaces. |
| Élevée | Bot et démonstration intégrée de l’étape 4 absents. |
| Moyenne | PGVector utilisé à la place de Qdrant demandé à l’étape 1. |
| Moyenne | Déploiement Compose limité à la base et documentation incomplète. |
| Moyenne | Résultats expérimentaux historiques sans preuve de reproduction complète. |

## F. Fonctionnalités avec preuves

Les tests exécutés confirment le comportement fonctionnel de la fusion RRF, de la déduplication, du reranking simulé, des métadonnées, des citations et de la clarification sur des entrées contrôlées. Ils ne prouvent pas la qualité des modèles ni la disponibilité de la base ou des interfaces en service.

## G. Travaux restants

1. Confirmer les services, les modèles et la persistance du socle sur l’environnement cible.
2. Préparer et annoter les données d’adaptation, adapter le reranker et comparer les trois configurations sur un jeu indépendant.
3. Finaliser le parcours photo utilisateur et vérifier les réponses sourcées sur des photographies représentatives.
4. Reproduire le scénario de tickets et sa démonstration dans l’environnement cible.
5. Réaliser le bot, le déploiement intégré, les mesures de performance et la documentation finale.
6. Faire réaliser une évaluation de sécurité distincte par une personne habilitée.

## H. Risques de régression

| Zone à préserver | Risque fonctionnel |
|---|---|
| `ingest.py`, `common.py` | Modification des embeddings ou de la structure d’index, résultats historiques incompatibles. |
| `agent.py`, `multimodal_search.py`, `rerank.py` | Perte de rappel, ordre différent ou citations manquantes. |
| `schemas.py`, `app.py`, `api.py` | Changement de contrat des réponses ou rupture du parcours textuel. |
| `workflow.py`, `mcp_client.py`, `mcp_server.py`, `maintenance_core.py` | Rupture de la préparation, de la pause ou de la création de tickets. |

## I. Ordre de finalisation proposé

Valider d’abord le socle de l’étape 1. Compléter ensuite l’étape 2 avec données, modèle adapté et photographie. Vérifier le scénario de l’étape 3 avec les services réels. Terminer par l’étape 4, son bot, son déploiement et sa démonstration. Aucun de ces travaux n’a été lancé pendant l’audit.

## J. Conclusion

| Validation | Verdict |
|---|---|
| Étape 1 | NON, preuves d’exécution et conformité Qdrant incomplètes. |
| Étape 2 | NON, adaptation et téléversement manquants. |
| Étape 3 | NON VÉRIFIÉ, scénario réel non reproduit et volet sécurité non évalué. |
| Étape 4 | NON, bot et déploiement intégré absents. |
| Démonstration finale | NON, parcours photo et messagerie incomplets. |
