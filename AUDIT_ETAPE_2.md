# MAINTiDOC — Audit technique de l’étape 2

## Périmètre et niveau de preuve

Audit statique du dépôt, sans lancement de l’application, des tests, de l’entraînement ou des modèles. Aucune requête à PGVector ou Ollama. Seul ce rapport est créé. Les lignes indiquées correspondent aux fichiers examinés.

**Verdict — étape 2 incomplète.** La chaîne documentaire multimodale est décrite dans le code. La photographie utilisateur, le reranking applicatif et le fine-tuning restent à réaliser. Le fonctionnement actuel est non vérifiable sans exécution.

| Niveau | Signification |
|---|---|
| Vu dans le code | Implémentation ou configuration identifiée statiquement |
| Rapport existant | Résultat enregistré dans le dépôt, exécution non reproduite |
| Déduit | Conséquence probable du chemin de code |
| Non vérifiable | État d’exécution ou provenance sans preuve suffisante |

## 1. Architecture existante

| Étape | Composants et flux |
|---|---|
| Ingestion | `ingest.py:79–159`, `ingest()` utilise LlamaIndex pour la lecture et le découpage, PyMuPDF pour les tableaux et images. `ingest_all.py` traite le catalogue documentaire. |
| Vision | `ingest.py:49–64`, `describe_image()` consulte le cache puis Ollama avec `qwen2.5vl:3b` par défaut. |
| Indexation | `common.py:8–24` configure BGE-M3 et CLIP. `ingest.py:135–141, 150–158` prépare descriptions et vecteurs, puis écrit dans PGVector. |
| Recherche textuelle | `agent.py:75–83`, `_query()` et `_search_text_scored()` récupèrent les candidats et appliquent les filtres avant de retenir les meilleurs résultats disponibles. |
| Recherche visuelle | `agent.py:91–108`, `_search_image_scored()` recherche les descriptions BGE-M3 et les vecteurs CLIP texte-image, puis déduplique par chemin. |
| Orchestration | `agent.py:125–165`, `_agent_pairs()` et `retrieve()` combinent routage par mots-clés et agent LangChain. `ask_structured()` construit la réponse avec Ollama. |
| Sortie | `schemas.py:6–33` définit `Citation` et `StructuredAnswer`. `agent.py:211–296` construit citations, incertitude et clarification. |
| Interfaces | `app.py:75–115, 139–170, 239–260` fournit Streamlit. `api.py:14–52` expose les questions et la restitution de figures existantes via FastAPI. |
| Évaluation | `eval_retrieval.py:22–55, 71–131` évalue la recherche. `rerank.py:12–27` charge le cross-encoder à la demande. |

Les modules de maintenance et de workflow coexistent dans `maintenance_core.py`, `workflow.py`, `mcp_client.py` et `mcp_server.py`. Ils concernent les étapes suivantes et doivent conserver leur comportement lors des évolutions de la recherche.

## 2. Inventaire et état des fonctionnalités

| Fonctionnalité | État constaté |
|---|---|
| Texte, tableaux, figures PDF | Extraction implémentée dans `ingest()`. Le rendu de page sert de repli si aucune image n’est extraite et si le texte contient « Figure ». |
| Description des figures | Appel VLM et cache implémentés. En cas d’échec, une description générique peut être indexée. |
| Recherche français | BGE-M3 utilisé pour le texte et les descriptions. CLIP standard utilisé pour la branche visuelle. Qualité réelle non vérifiable. |
| Réponses structurées | Pydantic valide la forme et certaines cohérences. Les citations sont construites à partir des passages retrouvés. |
| Photographie utilisateur | Aucun parcours identifié pour recevoir une photo et l’utiliser comme requête documentaire. |
| Reranking | Cross-encoder disponible dans `rerank.py`, utilisé par l’évaluation avec `--rerank`. Aucun appel dans `retrieve()`. |
| Adaptation | Aucun jeu d’apprentissage dédié, entraînement ou modèle adapté identifié. |
| Tests | `test_structured.py` contient des contrôles de schéma et des exemples de scores. `rapport_structure.txt` conserve un résultat antérieur. Exécution actuelle non vérifiable. |

## 3. Conformité des exigences

Les statuts portent sur l’implémentation observable. « Conforme » ne certifie pas le fonctionnement en service.

| N° | Exigence | Statut | Preuve, problème et évolution nécessaire |
|---|---|---|---|
| 1 | VLM ouvert | CONFORME | Vu dans `ingest.py:25, 49–64`, appel Ollama. Disponibilité et identité exacte du modèle non vérifiables. |
| 2 | Extraction et indexation | CONFORME | Vu dans `ingest.py:94–141, 155–158`. Vérifier la couverture effective des figures et schémas. |
| 3 | CLIP multilingue | PARTIEL | `common.py:14–19` charge CLIP standard. Prévoir une branche texte multilingue compatible avec les vecteurs image et la valider en français. |
| 4 | Fusion | PARTIEL | `agent.py:91–108` concatène et déduplique. Aucun score commun ni fusion par rang. Définir et évaluer une stratégie de fusion. |
| 5 | Reranking | PARTIEL | `rerank.py:20–27` et `eval_retrieval.py:38–42` existent. Intégration au parcours applicatif absente. |
| 6 | 800–1 500 exemples vérifiés | NON CONFORME | `eval_set*.json` contient des questions d’évaluation. Aucun jeu d’adaptation de cette taille identifié. |
| 7 | Reranker adapté | NON CONFORME | `rerank.py:8–17` charge un modèle préentraîné. Aucun artefact adapté ou procédure de fine-tuning identifié. |
| 8 | Trois configurations | PARTIEL | Rapports sans et avec modèle initial présents. Configuration adaptée manquante. |
| 9 | nDCG@5, MRR@10 | CONFORME | `eval_retrieval.py:45–55, 96–110` calcule et agrège les métriques. Résultats non reproduits. |
| 10 | Pydantic | CONFORME | `schemas.py:6–33`, `agent.py:229–296` couvrent citations, incertitude, clarification. Qualité des décisions à valider. |
| 11 | Texte et photographie | PARTIEL | `app.py` et `api.py` acceptent les questions textuelles. Aucune entrée photo d’équipement identifiée. |

### Dimensions et recherche multilingue

`common.py:23–24` déclare 1 024 dimensions pour BGE-M3 et 512 pour CLIP. Les deux espaces sont stockés séparément. Les dimensions déclarées sont cohérentes avec les modèles visés, sous réserve de mesurer les sorties réelles et les types de colonnes. Une égalité de dimensions ne suffit pas à garantir l’alignement des espaces.

La [fiche CLIP standard](https://huggingface.co/sentence-transformers/clip-ViT-B-32) distingue une [version multilingue](https://huggingface.co/sentence-transformers/clip-ViT-B-32-multilingual-v1). Cette dernière fournit un encodeur textuel aligné sur l’encodeur image CLIP d’origine. En français, la pertinence de la branche standard reste à mesurer. BGE-M3 fournit une seconde voie via les descriptions.

Dans `agent.py:93–107`, les candidats BGE précèdent les candidats CLIP. Le score CLIP est écarté, puis les chemins sont dédupliqués. Cette opération ne compare ni scores normalisés ni rangs communs. Les résultats provenant uniquement de CLIP ont un score absent pour le calcul d’incertitude.

## 4. Livrables de l’étape 2

| Livrable | Statut | Preuve et manque |
|---|---|---|
| L2.1 Module VLM | CONFORME | `ingest.py`, `describe_image()` et `data/descriptions.json`. Test réel non vérifiable. |
| L2.2 Pipeline RAG multimodal | PARTIEL | `ingest.py`, `common.py`, `agent.py`. Fusion à améliorer et reranking applicatif absent. |
| L2.3 Jeu d’adaptation | NON CONFORME | Aucun jeu dédié identifié. Les fichiers `eval_set.json` et `eval_set_hard.json` servent au test. |
| L2.4 Reranker adapté et versionné | NON CONFORME | `rerank.py` référence le modèle initial. Version adaptée non identifiée. |
| L2.5 Rapport comparatif | PARTIEL | Rapports enregistrés pour deux configurations, troisième absente. |
| L2.6 Application texte + photographie | PARTIEL | Interface textuelle et affichage de figures présents. Réception et analyse d’une photographie absentes. |

## 5. Problèmes techniques et résultats disponibles

| Gravité | Emplacement | Observation |
|---|---|---|
| Élevée | `app.py:101–115`, `api.py:14–52` | Aucun chemin d’entrée photo d’équipement. Le critère de validation photographique reste non satisfait. |
| Élevée | `agent.py:151–165`, `rerank.py:20–27` | Le reranker n’intervient pas dans la réponse applicative. |
| Élevée | `eval_set*.json`, `rerank.py` | Aucune adaptation ni séparation documentée entraînement/test identifiée. |
| Moyenne | `agent.py:91–108, 176–188` | Fusion sans classement commun. Incertitude fondée sur les scores disponibles et des seuils heuristiques. |
| Moyenne | `ingest.py:49–64` | Échec VLM suivi d’une description générique indexable, susceptible de dégrader la recherche textuelle. |
| Moyenne | `ingest.py:66–74, 155–158` | Suppression puis insertions séparées. Une interruption peut laisser l’index incomplet. |
| Moyenne | `agent.py:211–225, 285–292` | Citations dédupliquées par document et page, avec filtrage des scores faibles. Elles ne prouvent pas que chaque affirmation générée est soutenue. |
| Moyenne | `eval_retrieval.py:90–105` | Pages pertinentes absentes signalées sans arrêt de l’évaluation. Vérifier les avertissements avant de comparer. |

### Mesures enregistrées

| Jeu | Sans reranker nDCG@5 / MRR@10 | Initial nDCG@5 / MRR@10 |
|---|---|---|
| 35 questions | 0,981 / 0,979 | 0,989 / 0,986 |
| 30 questions difficiles | 0,946 / 0,928 | 0,884 / 0,860 |

Ces valeurs proviennent de `rapport_eval_famille.txt`, `rapport_eval_rerank.txt`, `rapport_eval_hard_famille.txt` et `rapport_eval_hard_rerank.txt`. Les quatre rapports indiquent un filtre par famille actif. Le reranker adapté est absent.

`eval_retrieval.py:22–42` applique la même méthode de sélection des candidats et le même choix de filtre aux configurations. Les candidats sont recalculés à chaque exécution. Les fichiers de résultats ne suffisent pas à démontrer l’identité des candidats, des versions de modèles et de l’index entre deux exécutions.

Les questions référencent des pages du corpus et certaines portent le marqueur `verifie`. La provenance des annotations et une séparation indépendante des futures données d’adaptation restent non vérifiables. Un risque de circularité existe si les mêmes documents ou reformulations servent à entraîner et tester.

Les écarts nDCG@5 sont de +0,008 et −0,062. Aucun test statistique apparié n’est identifié. Avec 30 à 35 questions, la significativité reste non vérifiable. Les résultats sont des observations enregistrées, sans garantie de généralisation.

`agent.py:29–30, 176–188` fixe les seuils 0,60 et 0,45. `test_structured.py` illustre quelques cas et vérifie la logique de seuil. Une calibration sur un jeu annoté suffisamment large reste à établir.

## 6. Dépendances et prérequis

| Élément | État ou prérequis |
|---|---|
| Python et bibliothèques | Versions figées dans `requirements.txt` pour LlamaIndex, LangChain, PyTorch, Sentence Transformers, Streamlit, FastAPI et Pydantic. Compatibilité d’installation non vérifiée. |
| Stockage | PostgreSQL avec extension pgvector, volume de `docker-compose.yml`, espace pour documents, images, cache et modèles. |
| Modèles | Ollama avec LLM et VLM disponibles, BGE-M3, CLIP et cross-encoder localement accessibles. État réel non vérifiable. |
| Calcul | RAM suffisante pour embeddings, VLM et reranker. GPU facultatif selon délais et modèle. Besoins précis à mesurer sur la machine. |
| Données | Photographies représentatives, documents associés, annotations vérifiées et jeux séparés pour entraînement et test. |

## 7. Fonctionnalités manquantes

| Fonction | Critère de fin |
|---|---|
| Recherche texte-image multilingue | Questions françaises évaluées sur des images pertinentes et des distracteurs. |
| Fusion et reranking | Résultats fusionnés de façon mesurable, reranker intégré au parcours choisi et citations conservées. |
| Adaptation | 800 à 1 500 exemples vérifiés, modèle adapté versionné et provenance documentée. |
| Comparaison | Trois configurations évaluées sur des candidats et jeux figés, métriques et limites documentées. |
| Photographie utilisateur | Entrée Streamlit et API, analyse de la photo, recherche documentaire, réponse sourcée ou clarification explicite. |
| Validation multimodale | Vérifier la pertinence des pages et des citations pour les réponses issues de photographies. |

## 8. Plan ordonné par priorité

| Priorité | Travail | Effort |
|---|---|---|
| 1 | Figer un état de référence et documenter modèles, corpus, filtres et résultats existants. | Faible |
| 2 | Constituer les données d’adaptation et un test indépendant, puis vérifier les annotations. | Élevé |
| 3 | Adapter et versionner le reranker, comparer les trois configurations. | Élevé |
| 4 | Évaluer la recherche multilingue et la fusion, puis intégrer le reranking retenu au parcours applicatif. | Moyen |
| 5 | Ajouter le parcours photographique et les clarifications associées aux citations. | Élevé |
| 6 | Exécuter les tests de non-régression et documenter les résultats observés. | Moyen |

## 9. Risques de régression

| Changement | Risque | Contrôle à prévoir |
|---|---|---|
| Fusion ou reranking | Baisse du rappel ou disparition de pages utiles | Comparer les classements par question et conserver la référence. |
| Encodeur texte-image | Désalignement des vecteurs | Vérifier dimensions, modèle image associé et recherche française. |
| Entrée photo | Réponse trop affirmative sur une image ambiguë | Évaluer les cas ambigus et vérifier les demandes de précision. |
| Construction des citations | Sources éloignées de la réponse | Contrôler manuellement les pages et les affirmations. |
| Recherche partagée | Modification des résultats des workflows existants | Rejouer les tests de maintenance et de workflow après autorisation. |

## 10. Vérifications à exécuter par le propriétaire

Commandes non exécutées pendant cet audit. Les évaluations et tests peuvent charger des modèles ou contacter des services. Vérifier au préalable la disponibilité locale des modèles et l’absence de téléchargement automatique. Les lancer uniquement lorsque ces conditions sont réunies.

| Vérification | Commande PowerShell |
|---|---|
| Services existants | `docker compose ps` |
| Modèles Ollama installés | `ollama list` |
| Dépendances installées | `.\venv\Scripts\python.exe -m pip check` |
| Comptage texte | `docker compose exec db psql -U rag -d ragdb -c "SELECT count(*) FROM data_text_chunks;"` |
| Comptage images | `docker compose exec db psql -U rag -d ragdb -c "SELECT count(*) FROM data_images_clip;"` |
| Référence difficile | `.\venv\Scripts\python.exe eval_retrieval.py --set eval_set_hard.json` |
| Reranker initial | `.\venv\Scripts\python.exe eval_retrieval.py --set eval_set_hard.json --rerank` |
| Tests structurés | `.\venv\Scripts\python.exe test_structured.py` |
| Interface | `.\venv\Scripts\python.exe -m streamlit run app.py` |

Contrôler également les dimensions effectives des embeddings, les avertissements de pages absentes, les sources et la latence. Le test photographique et la comparaison avec un modèle adapté ne sont pas disponibles dans le parcours actuel identifié.

## Conclusion

Étape 2 complète — **Non**. Les trois écarts prioritaires sont le jeu d’adaptation et le reranker adapté, l’intégration du reranking avec une comparaison reproductible, et le parcours photographique. Les fonctionnalités existantes sont identifiées dans le code. Leur fonctionnement actuel reste non vérifiable sans exécution.
