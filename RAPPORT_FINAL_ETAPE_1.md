# MAINTiDOC — Rapport final de l’étape 1

## 1. État initial

Le dépôt possédait un pipeline PyMuPDF/LlamaIndex, une API FastAPI, une interface Streamlit, PGVector et une génération Ollama. Le rapport global indiquait des lacunes documentaires, l’absence d’OCR identifié et un écart entre PGVector et Qdrant demandé par la feuille de route.

L’état réel a été examiné sans démarrer de service ni réindexer de document. Une connexion PostgreSQL en lecture seule a trouvé 43 passages et 5 images. Les vecteurs mesurent respectivement 1 024 et 512 dimensions. Seuls 12 passages sur 43 portent une version explicite. Les 5 images portent document et page, sans version explicite.

## 2. Fichiers examinés

`AUDIT_GLOBAL_MAINTIDOC.md`, `README.md`, `ingest.py`, `ingest_all.py`, `common.py`, `agent.py`, `api.py`, `app.py`, `schemas.py`, `requirements.txt`, `docker-compose.yml`, `.streamlit/config.toml`, ainsi que les tests documentaires et multimodaux concernés.

Les modules de maintenance, MCP et workflow ont été préservés. Les aspects de cybersécurité et les contrôles d’accès n’ont pas été évalués pendant cette intervention. Leur conformité reste NON VÉRIFIÉE.

## 3. Modifications réalisées

| Fichier | Modification |
|---|---|
| `README.md` | Architecture actuelle, installation, ingestion, API, modèles et écart Qdrant. |
| `document_text.py` | Extraction de page, recours facultatif à l’OCR local et découpage avec métadonnées. |
| `ingest.py` | Détection en lecture seule d’un document/version déjà indexé. Ajout des nouvelles versions sans suppression des anciennes. Répertoire d’images distinct par contenu et version. |
| `app.py` | Conservation des PDF téléversés dans un emplacement distinct pour chaque contenu/version. Message explicite si ingestion ignorée. |
| `agent.py` | Refus de générer une réponse en l’absence de références suffisantes. Les références sans document ou page valide sont écartées. Version absente indiquée comme inconnue. |
| `test_document_text.py` | Tests de PDF en mémoire, découpage, OCR simulé, ingestion déjà présente, absence de résultat et API simulée. |
| `RAPPORT_FINAL_ETAPE_1.md` | Présent rapport. |

Aucune donnée existante n’a été supprimée ou réindexée. Les changements de code n’ont pas été utilisés pour écrire dans la base réelle.

## 4. Fonctionnalités documentaires

Les nouvelles pages conservent source, page, version, famille et métadonnées. L’OCR est tenté pour une page sans texte contenant des images. Il dépend de Tesseract et de ses données linguistiques locales. Une indisponibilité est signalée. L’OCR réel n’a pas été vérifié dans cet environnement.

Une source/version déjà présente est ignorée. Les lignes historiques sans version sont considérées comme `1.0` pour cette détection uniquement. Les versions différentes sont ajoutées. La détection n’est pas atomique entre plusieurs processus et une ingestion interrompue peut laisser une version partielle. Aucune réparation automatique des données historiques n’est effectuée.

Le parcours textuel utilise les passages retrouvés, le contexte et les citations document/page. Les citations listent les références retrouvées et ne garantissent pas que chaque affirmation générée est justifiée. Une référence historique sans version est présentée comme inconnue.

## 5. Tests et résultats

| Vérification | Résultat |
|---|---|
| Dépendances | `pip check` réussi. |
| Syntaxe des fichiers modifiés | Analyse syntaxique réussie avant la dernière modification mineure de `agent.py`, puis import de ce module dans les tests réussis. |
| Suite hors ligne | 28 tests réussis, dont extraction PDF en mémoire, découpage, métadonnées, absence de résultat et API avec agent simulé. |
| PostgreSQL réel | Lecture seule réussie. Colonnes `vector(1024)` et `vector(512)`. Filtre documentaire sur `manuel_pompe_p200.pdf` renvoyant 2 passages. |
| BGE-M3 réel | Modèle local chargé pour une recherche textuelle. Configuration locale de dimension 1 024. |
| Ollama réel | `llama3.2:3b` disponible. Une question sur le débit de P-200 a reçu une réponse de 40 m3/h et deux citations du manuel, pages 1 et 2. |
| Streamlit réel | NON VÉRIFIÉ. |
| OCR réel | NON VÉRIFIÉ. |

L’essai réel utilisait `RERANK_ENABLED=0`, une connexion PostgreSQL en lecture seule et `perform_setup=False` pour éviter toute création d’index. Il a été répété après correction de l’affichage du terminal. Aucun téléchargement de modèle n’a été demandé.

Commande des tests simulés exécutés depuis la racine sous PowerShell :

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.\venv\Scripts\python.exe -B -m unittest -q test_document_text test_photo_analysis test_rerank_integration test_multimodal_search test_multimodal_integration
```

## 6. PGVector et Qdrant

PGVector est conservé. Le manifeste Compose prévoit un volume PostgreSQL persistant. La persistance après redémarrage n’a pas été testée et Docker n’était pas disponible dans le terminal utilisé.

PGVector permet de conserver les métadonnées et les vecteurs dans PostgreSQL, avec un seul moteur de données à exploiter. Qdrant répondrait au choix explicite de la feuille de route et ajouterait un service et un modèle de collections distincts.

Une migration éventuelle demanderait des collections séparées, les dimensions appropriées, la reprise des métadonnées et une comparaison des recherches avant bascule. La compatibilité des résultats et la persistance devraient être vérifiées. Aucune migration n’a été lancée.

## 7. Compatibilité et limites

Les schémas de réponse, la fusion RRF, le reranker, les modules photo et le workflow de tickets restent en place. Les tests simulés de ces parcours passent. Les services réels multimodaux et de tickets n’ont pas été rejoués pendant cette étape.

L’index historique contient des versions manquantes. La qualité de chaque citation et la couverture des documents nécessitent des essais supplémentaires. Les tests de contrôle d’accès documentaire n’ont pas été réalisés. Une validation indépendante de ce volet reste nécessaire.

## 8. État des livrables

| Référence | Statut | Motif |
|---|---|---|
| L1.1 | CONFORME | Architecture, modèles, flux et lancement documentés dans `README.md`. |
| L1.2 | PARTIEL | Extraction, découpage et prévention des réingestions identiques implémentés. OCR réel et ingestion complète non vérifiés. |
| L1.3 | PARTIEL | PGVector réel lu, dimensions confirmées. Qdrant non utilisé ; persistance après redémarrage non vérifiée. |
| L1.4 | PARTIEL | Une réponse textuelle réelle avec citations réussie. Routes FastAPI testées avec agent simulé. |
| L1.5 | NON VÉRIFIÉ | Interface et affichage présents dans le code. Session interactive non exécutée. |
| L1.6 | PARTIEL | Tests documentaires exécutés. Contrôle d’accès et rapport de validation correspondant non évalués. |

## 9. Verdict

**Étape 1 non terminée au regard du cahier des charges complet.** Le socle textuel a réussi une requête réelle en lecture seule et les tests fonctionnels passent. L’écart Qdrant, l’OCR réel, l’interface interactive et la validation des accès restent à traiter ou à vérifier. Aucune étape suivante n’a été engagée.
