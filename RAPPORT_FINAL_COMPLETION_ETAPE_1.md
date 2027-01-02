# MAINTiDOC — Finalisation de l’étape 1

## 1. État initial

Les rapports `AUDIT_GLOBAL_MAINTIDOC.md`, `RAPPORT_FINAL_ETAPE_1.md`, `RAPPORT_VALIDATION_FINALE_ETAPE_1.md` et `RAPPORT_AUDIT_AUTOMATISE_ETAPE_1.md` ont été consultés. Le socle textuel existait avec PyMuPDF/LlamaIndex, BGE-M3, PGVector, Ollama, FastAPI et Streamlit.

## 2. Problèmes identifiés

- Tesseract indisponible pour PyMuPDF, langues françaises et anglaises non confirmées.
- Une abstention courte « Information absente. » avait conservé des citations.
- Versions historiques incomplètes et écart entre PGVector et Qdrant demandé.
- Validation interactive navigateur et contrôle d’accès non vérifiés.

## 3. Fichiers modifiés

| Fichier | Intervention |
|---|---|
| `agent.py` | Reconnaissance des abstentions courtes et réponses vides. |
| `test_document_text.py` | Deux tests de régression pour les abstentions et les citations. |
| `RAPPORT_FINAL_COMPLETION_ETAPE_1.md` | Présent rapport. |

Les autres modules et la configuration sont restés inchangés. Aucune donnée historique, aucun index ni volume n’a été modifié.

## 4. Corrections réalisées

Une réponse vide, « Information absente. » ou le marqueur `INFORMATION_ABSENTE` déclenche une abstention sans citation, avec incertitude élevée. Une réponse documentaire normale conserve ses citations. La détection reste heuristique et ne garantit pas que chaque affirmation du modèle est étayée.

## 5. Tests exécutés

| Vérification | Résultat |
|---|---|
| `pip check` | Réussi. |
| `ast.parse` sur les fichiers Python racine | 28 fichiers analysés sans erreur. |
| `unittest test_document_text` | 7 tests réussis, dont OCR simulé, découpage, métadonnées, ingestion déjà présente et API simulée. |
| Suite fonctionnelle hors ligne du README | 30 tests réussis, modèles et services simulés pour les parcours concernés. |
| FastAPI via `TestClient` | Réponses réelles avec PostgreSQL et Ollama, détails ci-dessous. |
| Streamlit via `AppTest` | Démarrage et question P-200 réussis, sans exception, avec réponse et badges de citations. Aucun navigateur interactif utilisé. |

Les essais applicatifs ont utilisé `PGOPTIONS=-c default_transaction_read_only=on`, `perform_setup=False`, `RERANK_ENABLED=0` et les modèles locaux en mode hors ligne. Aucun modèle n’a été téléchargé.

## 6. OCR réel

`shutil.which("tesseract")` ne trouve pas le programme. `pymupdf.get_tessdata()` renvoie « No tessdata specified and Tesseract is not installed ». L’OCR réel et les langues `fra` et `eng` restent NON VÉRIFIÉS. Le test OCR simulé réussit. Aucun logiciel n’a été installé.

### Installation proposée sous Windows, soumise à autorisation

1. Choisir un installateur Windows maintenu depuis les [liens de la documentation Tesseract](https://tesseract-ocr.github.io/tessdoc/Downloads). Les installateurs UB Mannheim sont mentionnés par le projet.
2. Installer Tesseract avec les données `eng.traineddata` et `fra.traineddata`, puis rendre le dossier du programme accessible dans le PATH. Vérifier le répertoire `tessdata` et sa disponibilité pour PyMuPDF.
3. Vérifier `tesseract --version`, `tesseract --list-langs` et `pymupdf.get_tessdata()`. La [documentation des données linguistiques](https://tesseract-ocr.github.io/tessdoc/Data-Files) décrit les fichiers requis.
4. Tester un PDF scanné de démonstration hors index réel avec `OCR_LANGUAGE=fra+eng`, puis vérifier le texte et le numéro de page.

L’installation système et l’essai OCR réel attendent l’autorisation. Aucun document existant ne doit être réindexé automatiquement.

## 7. PGVector et persistance

Lecture seule confirmée. Le volume Docker `projetag_pgdata` est monté sur `/var/lib/postgresql/data`, également déclaré par PostgreSQL comme répertoire de données.

| Table | Lignes | Dimensions | Versions renseignées |
|---|---:|---:|---:|
| `data_text_chunks` | 43 | 1024 | 12 |
| `data_images_clip` | 5 | 512 | 0 |

Les métadonnées source et page avaient été constatées sur toutes les lignes dans l’audit précédent. La persistance est configurée et le montage a été observé. La conservation après redémarrage reste NON VÉRIFIÉE. Aucun redémarrage n’a été effectué.

### Choix Qdrant

| Option | Conséquences |
|---|---|
| Conserver PGVector | Maintient le service et les index actuels. L’écart au cahier des charges doit être accepté explicitement. |
| Préparer Qdrant en parallèle | Créer ultérieurement des collections distinctes pour les dimensions 1024 et 512, copier les vecteurs et métadonnées, adapter les accès applicatifs et comparer les résultats. Nécessite un service et un stockage supplémentaires. |
| Basculer après validation | Exige une comparaison des recherches et un plan de retour à PGVector. Toute migration et bascule restent soumises à autorisation. |

## 8. API et RAG

`GET /health` retourne 200. `POST /ask` sur le débit de P-200 retourne 200, 40 m³/h et les pages 1 et 2 de `manuel_pompe_p200.pdf`. Le PDF a deux pages et la page 1 contient le débit. La question sur le royaume fictif ZYX-9999 retourne une abstention avec incertitude élevée et sans citation. Les appels utilisent le transport ASGI avec les services réels, sans serveur réseau indépendant.

Les nouvelles variantes d’abstention ont été vérifiées avec un LLM simulé. Les erreurs générales d’API restent gérées par le mécanisme existant.

## 9. Streamlit

AppTest a exécuté le script et posé la question P-200. La réponse comporte les badges document et pages 1 et 2. Le rendu visuel navigateur reste NON VÉRIFIÉ. Aucun ticket ou parcours photo n’a été modifié.

## 10. Contrôle d’accès

NON VÉRIFIÉ. L’analyse des permissions et les tests d’exclusion ou de fuite documentaire n’ont pas été réalisés. Aucune conformité des contrôles d’accès ne peut être déduite des essais fonctionnels. Une validation indépendante reste nécessaire.

## 11. Écarts restants

OCR réel non validé, versions historiques absentes sur une partie des données, choix Qdrant non arbitré, validation d’accès non réalisée et rendu navigateur non vérifié. Les réponses générées peuvent encore contenir des erreurs malgré les références associées.

## 12. Statuts finaux

| Livrable | Statut | Motif |
|---|---|---|
| L1.1 | CONFORME | Architecture et lancement documentés. |
| L1.2 | PARTIEL | Extraction et découpage testés, OCR réel bloqué. |
| L1.3 | PARTIEL | PGVector et volume confirmés, Qdrant non utilisé. |
| L1.4 | PARTIEL | API, réponse et abstention testées, couverture de pertinence limitée. |
| L1.5 | PARTIEL | AppTest réussi, rendu navigateur non vérifié. |
| L1.6 | PARTIEL | Tests fonctionnels réussis, contrôle d’accès non vérifié. |

**Verdict — étape 1 non terminée au regard du cahier des charges complet.** Les points restants nécessitent les validations indiquées. Aucune étape 2 n’a été engagée.

## 13. Validation manuelle dans Chrome

L’application Streamlit a été lancée temporairement avec les modèles locaux, PostgreSQL en lecture seule et la création automatique des tables désactivée. Deux sessions de navigateur ont été utilisées. Le serveur temporaire a été arrêté à la fin des essais.

| Essai réel | Observation |
|---|---|
| Démarrage | Première tentative bloquée au chargement, puis accueil affiché après relancement local. Base connectée, 43 passages et 5 images CLIP. |
| « Quel est le débit nominal de la pompe P-200 ? » | 40 m³/h. Le manuel public contient cette valeur page 1. Badges `manuel_pompe_p200.pdf v1.0 p.1` et `p.2` affichés. La page 2 traite d’autres éléments. |
| « Quelle est la pression nominale de refoulement de la pompe P-200 ? » | 6 bar, confirmé page 1 du même manuel. Les pages 1 et 2 sont de nouveau affichées. |
| « Quelle est la capitale du royaume fictif ZYX-9999 ? » | « Les passages retrouvés ne suffisent pas pour répondre avec une référence documentaire. » Incertitude élevée, aucune citation. |
| « Peux-tu détailler ? » dans une session neuve | Demande de précision, incertitude élevée, aucune citation. |
| Même relance après les échanges précédents | Génération restée en cours pendant plusieurs minutes. Aucun résultat final observé avant fermeture de la session. |

Les badges de citations sont visibles. Pour les deux réponses P-200, la page 1 porte la valeur demandée. La page 2 existe, mais ne confirme pas cette valeur. La liste de citations inclut donc une page supplémentaire peu pertinente dans ces essais.

### Captures

![Réponses P-200](captures_validation_etape_1/reponses_p200.png)

![Clarification en session neuve](captures_validation_etape_1/clarification.png)

### Limites et anomalies

- Le premier démarrage a affiché une page partielle pendant un chargement prolongé. Le second lancement a abouti.
- La relance imprécise avec historique n’a pas abouti pendant la période observée. Le comportement peut différer de celui d’une session neuve.
- Aucun téléversement, réindexation, ticket ou changement de document n’a été déclenché. Les parcours d’écriture et les autres fonctionnalités n’ont pas été validés en interaction réelle.
- Les contrôles d’accès restent NON VÉRIFIÉS. Les essais manuels ont utilisé les exemples et le manuel de démonstration public.
- Les tests OCR réel et de persistance après redémarrage restent non réalisés. Aucun logiciel ni modèle n’a été installé ou téléchargé.

### Statuts après validation manuelle

| Livrable | Statut | Motif |
|---|---|---|
| L1.1 | CONFORME | Architecture documentée. |
| L1.2 | PARTIEL | Extraction testée précédemment, OCR réel toujours bloqué. |
| L1.3 | PARTIEL | PGVector utilisé, écart Qdrant toujours ouvert. |
| L1.4 | PARTIEL | Deux réponses exactes et une abstention observées, pertinence des citations et relance avec historique à approfondir. |
| L1.5 | PARTIEL | Accueil, questions, réponses et badges vérifiés dans Chrome. Relance avec historique non aboutie. |
| L1.6 | PARTIEL | Résultats automatisés précédents disponibles, contrôle d’accès non vérifié. |

**Verdict actualisé — étape 1 non terminée.** Le parcours textuel manuel fonctionne sur les exemples vérifiés. Les limites ci-dessus restent ouvertes. Aucune étape 2 n’a été engagée.

## Corrections et validation L1.4

### Causes et modifications

La sélection des citations conservait des passages récupérés même lorsqu'ils ne soutenaient pas directement la réponse. La sélection finale vérifie maintenant des indices textuels et numériques dans les passages et conserve au maximum trois références. Les identifiants de source demandés au modèle sont retirés du texte affiché. Les libellés de référence recopiés par le modèle sont également retirés avant la vérification des éléments factuels.

Les relances courtes pouvaient être transmises sans sujet explicite à la recherche. La résolution réutilise désormais les échanges précédents et les références explicites d'équipement. Un délai HTTP configurable et une limite de récursion encadrent les appels au modèle et à l'agent. Le délai HTTP ne garantit pas une durée totale maximale de la requête.

Fichiers concernés par cette intervention : `agent.py`, `test_document_text.py`, `test_rerank_integration.py` et le présent rapport. Le test de reranking simulé utilise des passages et une réponse cohérents avec les citations attendues. Les autres modifications déjà présentes dans le dépôt ont été conservées.

### Tests et résultats

La suite hors ligne de 37 tests a réussi, ainsi que `pip check`. Commande de la suite avec modèles simulés selon les tests : `python -B -m unittest -q test_document_text test_photo_analysis test_rerank_integration test_multimodal_search test_multimodal_integration`. Les variables hors ligne ont été activées.

Les appels API ci-dessous ont utilisé TestClient avec PostgreSQL en lecture seule, les modèles locaux et Ollama réel. La création automatique de tables par PGVector a été désactivée pour cette vérification. `/health` a renvoyé 200 et les six appels `/ask` ont renvoyé 200.

| Scénario | Résultat réel | Références | Durée |
|---|---|---|---|
| Débit P-200 | 40 m3/h | manuel_pompe_p200.pdf, page 1 | 19,2 s |
| Royaume fictif ZYX-9999 | Abstention faute de référence | Aucune | 4,4 s |
| Relance vague sans historique | Demande de précision | Aucune | 0,0 s |
| Précision « pompe P-200 » | 40 m3/h | Même document, page 1 | 7,9 s |
| Relance avec historique | 6 bar | Même document, page 1 | 13,0 s |
| Débit et arrêt | 40 m3/h et procédure d'arrêt | Même document, pages 1 et 2 | 25,0 s |

Avant correction, les essais manuels affichaient les pages 1 et 2 pour une valeur présente page 1. Une relance réelle avait également duré environ 161 s avant une abstention. Après correction, les essais ci-dessus citent la page 1 seule pour les valeurs et les deux pages pour la question à deux volets.

### Verdict L1.4

**PARTIEL** — les scénarios testés réussissent. La sélection des citations repose sur des heuristiques lexicales et numériques, sans garantie de justification sémantique pour toute paraphrase. Les délais restent dépendants du service et aucune campagne exhaustive sur d'autres documents n'a été réalisée. Le parcours interactif Streamlit n'a pas été retesté dans cette intervention. Aucun index n'a été modifié et L1.5 n'a pas été commencé.
