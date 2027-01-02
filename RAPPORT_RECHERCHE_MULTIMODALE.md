# MAINTiDOC — Recherche multimodale, phase 2

## Changements

La recherche de figures combine désormais les rangs BGE-M3 et CLIP avec Reciprocal Rank Fusion (RRF). Le texte français peut utiliser l’encodeur CLIP multilingue lorsqu’il est disponible localement. BGE-M3 reste inchangé pour le texte et les descriptions.

L’encodeur image reste `clip-ViT-B-32`. Le chargement multilingue est limité au cache local et vérifie la dimension annoncée par le modèle. En cas d’absence ou d’échec, un avertissement est émis et la branche textuelle CLIP standard est conservée. Ce repli ne valide aucune qualité multilingue.

## Modèles et dimensions

| Modèle | Usage | Dimension |
|---|---|---:|
| BAAI/bge-m3 | Texte et descriptions | 1 024 déclarées |
| clip-ViT-B-32 | Images et repli textuel | 512 déclarées |
| sentence-transformers/clip-ViT-B-32-multilingual-v1 | Requête textuelle multilingue | 512 selon la fiche du modèle |

La [fiche officielle du modèle](https://huggingface.co/sentence-transformers/clip-ViT-B-32-multilingual-v1) confirme son alignement sur l’encodeur image CLIP original. La configuration CLIP présente dans le cache local indique `projection_dim: 512`. La sortie de chaque requête CLIP et de chaque image à indexer est contrôlée avant utilisation.

`common.py` conserve les colonnes déclarées à 1 024 et 512 dimensions. Les dimensions des colonnes réellement présentes en base et la provenance de tous les vecteurs historiques restent non vérifiées. Le modèle multilingue n’était pas présent dans le cache standard examiné. Aucun modèle n’a été téléchargé ni chargé pour cet audit.

## Index existants et migration

Si les images historiques ont été encodées par le même `clip-ViT-B-32`, la branche textuelle multilingue peut interroger ces vecteurs sans réindexation. Aucun index ni donnée n’a été supprimé ou réécrit pendant cette intervention.

Si la provenance est différente ou inconnue, conserver `CLIP_TEXT_MULTILINGUAL=0` jusqu’à vérification. Une migration éventuelle doit créer un index séparé avec la provenance et la dimension du modèle image, réencoder les images dans ce nouvel index, comparer les résultats puis basculer explicitement. Le retour à l’ancien index doit rester possible. Aucun outil de migration n’est fourni dans cette phase. L’ingestion existante remplace les entrées du même nom de PDF, elle ne constitue donc pas une commande de migration sûre.

## Fusion et configuration

Pour chaque image distincte, le score de fusion est la somme de `poids / (K + rang)` pour les moteurs qui la retournent. Le rang commence à 1. Les doublons d’un même moteur ne votent qu’une fois. L’identité repose sur le chemin normalisé, ou l’identifiant du nœud si le chemin manque. Les égalités conservent l’ordre d’apparition.

Les métadonnées du premier nœud retenu sont conservées, notamment document, version et page. Le score BGE d’origine reste disponible pour les seuils d’incertitude. Un résultat uniquement CLIP conserve un score d’incertitude absent. Le score RRF ne représente pas une probabilité de pertinence.

| Variable | Défaut | Rôle |
|---|---|---|
| `CLIP_TEXT_MULTILINGUAL` | `1` | Utiliser le modèle multilingue local. `0` force le texte CLIP standard. |
| `USE_CLIP` | `1` | Activer la branche CLIP. |
| `MULTIMODAL_CANDIDATES` | `8` | Nombre maximal de candidats demandés par moteur avant filtrage. |
| `MULTIMODAL_TOP_K` | `4` | Nombre maximal de résultats fusionnés. |
| `RRF_K` | `60` | Constante positive ou nulle de lissage. |
| `RRF_TEXT_WEIGHT` | `1` | Poids strictement positif de BGE. |
| `RRF_CLIP_WEIGHT` | `1` | Poids strictement positif de CLIP. |

Les erreurs d’une branche permettent le repli sur l’autre. Si les deux branches échouent, la recherche signale une erreur. Les filtres de résultats existants restent appliqués.

## Fichiers modifiés

| Fichier | Changement |
|---|---|
| `common.py` | Chargement local du texte multilingue et repli standard. |
| `agent.py` | Recherche par branche, fusion RRF et conservation de l’ordre multimodal dans le parcours agent. |
| `ingest.py` | Vérification de dimension avant insertion du vecteur image. |
| `multimodal_search.py` | Nouveau module de fusion et validation des dimensions. |
| `test_multimodal_search.py` | Tests déterministes de fusion et de repli. |
| `test_multimodal_integration.py` | Raccordement et chargement simulés. |
| `RAPPORT_RECHERCHE_MULTIMODALE.md` | Présent document. |

## Vérifications réalisées

| Vérification | Résultat réel |
|---|---|
| Tests unitaires et raccordement simulé | 10 tests réussis. Fusion, doublons, métadonnées, rangs, listes vides, erreurs, dimensions, requête française contrôlée, chargement et repli simulés. |
| Syntaxe Python | Analyse syntaxique réussie. |
| Dépendances | `pip check` indique `No broken requirements found`. |
| Versions installées | Sentence Transformers 6.3.0, Transformers 5.25.1, Torch 2.15.0, intégration PGVector 0.10.0, pgvector 0.5.1. |
| API de chargement | Import de `SentenceTransformer` réussi, paramètre `local_files_only` présent. |
| Base et modèles réels | Non vérifiés. Docker indisponible dans cet environnement. |

## Reproduire les tests hors ligne

Depuis la racine du projet, sous PowerShell avec l’environnement installé.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
.\venv\Scripts\python.exe -B -m unittest -v test_multimodal_search test_multimodal_integration
.\venv\Scripts\python.exe -B -m pip check
```

Les tests de recherche française utilisent des classements simulés. Ils vérifient le raccordement et la fusion, sans mesurer la pertinence des encodeurs. Une évaluation réelle sur des photographies et des questions françaises annotées reste nécessaire avant de conclure sur la qualité.

## Limites

La compatibilité du modèle multilingue est établie par sa fiche et par les dimensions documentées. Son chargement réel et ses résultats restent à vérifier après mise à disposition locale. La recherche PGVector, les réponses complètes, la latence et les tests de non-régression avec les services réels restent non vérifiés. Les seuils d’incertitude existants ne sont pas recalibrés par cette phase.
