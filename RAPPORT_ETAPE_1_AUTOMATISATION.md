# Étape 1 — état après validation

> État historique ci-dessous. Le [complément de réalisation](RAPPORT_COMPLEMENT_PROGRESS_ETAPES_1_2.md) documente les nouveaux essais OCR et PostgreSQL de staging.

Les traitements nouveaux travaillent en staging. Les lectures de PostgreSQL ont été effectuées en transaction par défaut en lecture seule. Aucun index de production n’a été réindexé.

| Livrable | État | Preuve et limite |
|---|---|---|
| L1.1 Documentation | DONE | Architecture et pipeline inventoriés dans le rapport global et le README existant. |
| L1.2 Ingestion | PARTIAL | 8 documents, 12 pages/chunks en staging. Provenance et déduplication conservées. OCR bloqué par Tesseract absent. Un tableau synthétique extrait correctement, aucun tableau réel confirmé. |
| L1.3 Index | PARTIAL | 43 passages de dimension 1024 et 5 images de dimension 512 en base. Les 31 passages et 5 images de testMain.pdf n’ont pas les champs access/family/version. Qdrant demandé au sujet reste hors périmètre sans migration autorisée. |
| L1.4 RAG/API | PARTIAL | Deux réponses réelles avec pages correctes et une abstention vérifiées. Validation limitée à ces cas. Isolation du reranker ajoutée après des erreurs natives Ollama observées. |
| L1.5 Streamlit | DONE | AppTest avec API ASGI et services réels, réponse P-200 et citation page 1 affichées, aucune exception. Navigateur interactif non testé. |
| L1.6 Tests et accès | PARTIAL | Contrôles ciblés accès et structure réussis. Les métadonnées d’accès absentes des documents historiques empêchent de garantir leur cloisonnement. |

## Recherche et ingestion

Le staging conserve source, page et empreinte des documents et ne remplit pas artificiellement les métadonnées absentes. Le découpage privilégie les limites de phrases avec une cible de 900 caractères et un chevauchement de 120. Les figures ne sont extraites que pour les documents publics catalogués. Aucun schéma industriel exploitable n’a été extrait des deux documents publics locaux examinés.

Sur les 12 questions historiques du protocole commun, les nDCG@5 mesurés sont 0,9692 en lexical, 0,6039 en vectoriel, 0,8968 en hybride et 0,9692 après reranking. Les jugements historiques ne constituent pas une référence indépendante. Ces chiffres ne démontrent pas une qualité généralisable.

## Preuves

- [API et AppTest réels](staging_l2/runs/global_01/live_final/live.json) — P-200, 40 m3/h, page 1 en 48,124 s ; C-310, 8 bar, page 1 en 47,336 s ; équipement fictif, abstention en 14,617 s. AppTest 48,337 s.
- [Base en lecture seule](staging_l2/runs/global_01/db_audit_sources/database.json)
- [OCR et tableau](staging_l2/runs/global_01/ocr_tables_v2/ocr_tables.json) — Tesseract et données linguistiques indisponibles. Tableau testé sur PDF synthétique.
- [Contrôles réels](staging_l2/runs/global_01/readonly_final/readonly.json) — 17/17 accès et 19/19 structure.
- [Suite finale](staging_l2/runs/global_01/tests_final/global_tests.json) — 150 tests unitaires, 18 MCP, 26 workflow, pip check et contrôles complémentaires réussis. Ces suites comprennent des simulations et services isolés.
- [Recherche](staging_l2/runs/global_01/search/search.json)

## Actions restantes

Installer/configurer Tesseract et les langues fra/eng avec autorisation, puis tester un PDF scanné réel en staging. Faire approuver une politique explicite pour les documents historiques sans droits avant tout changement en production. Évaluer davantage de questions et de documents annotés indépendamment. Toute migration Qdrant ou correction des métadonnées de production nécessite une décision distincte.
