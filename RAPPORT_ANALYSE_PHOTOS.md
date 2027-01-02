# MAINTiDOC — Analyse des photographies

## État initial

L’ingestion décrit les images des PDF avec Qwen via Ollama. La recherche utilise BGE-M3, CLIP, RRF et le reranker. Streamlit et FastAPI acceptent des questions textuelles. L’analyse d’une image déjà indexée ne constitue pas une analyse d’une photographie utilisateur.

## Parcours interne ajouté

`agent.ask_photo()` accepte une image PIL déjà décodée en mémoire. `photo_analysis.observe_photo()` sollicite le VLM configuré par l’ingestion et attend une observation structurée. La famille proposée reste une hypothèse. Une analyse absente ou incertaine déclenche une demande de clarification.

Pour une famille proposée comme identifiable, la description sert à chercher des passages et figures. Les listes sont fusionnées par RRF puis réordonnées avec le reranker existant. La génération distingue les observations visuelles des références documentaires. `PhotoAnswer` conserve citations et incertitude dans une sortie Pydantic.

## Fichiers modifiés

| Fichier | Rôle |
|---|---|
| `photo_analysis.py` | Observation VLM en mémoire. |
| `schemas.py` | Observation et réponse structurées. |
| `agent.py` | Recherche documentaire et génération pour la photographie. |
| `common.py` | Chargement local uniquement des encodeurs BGE et CLIP standard. |
| `test_photo_analysis.py` | Tests fonctionnels simulés. |
| `RAPPORT_ANALYSE_PHOTOS.md` | Présent rapport. |

## Intégration et contrôles

Le parcours reste interne. Aucun nouveau téléversement Streamlit ou FastAPI n’est exposé. Les contrôles de sécurité demandés pour la réception de fichiers n’ont pas été réalisés. La fonctionnalité de téléversement et ses tests associés sont donc incomplets.

Les images fournies à la fonction interne sont transmises en mémoire au VLM configuré. Ce parcours ne crée aucun fichier photo local. Le comportement de conservation côté service Ollama dépend de son déploiement et n’a pas été vérifié.

## Tests exécutés

| Vérification | Résultat |
|---|---|
| Image PIL générée en mémoire | Réussie avec VLM simulé. |
| VLM indisponible | Clarification testée avec simulation. |
| Identification incertaine | Clarification testée avec simulation. |
| Recherche, RRF, reranker et citations | Raccordement testé avec services simulés. |
| Recherche textuelle et multimodale | Tests existants simulés réussis. |
| Format, fichier corrompu, taille et téléversement | Non réalisés. |
| Qwen, PGVector et réponse réelle sur photographie | Non vérifiés. |

La suite hors ligne a obtenu 23 tests réussis. Aucun modèle n’a été téléchargé et aucune base n’a été modifiée pendant les tests.

## Limites

La qualité de l’identification et des observations visuelles n’est pas garantie par le schéma. Aucune mesure sur des photographies réelles d’équipements n’est disponible. Le parcours utilisateur complet reste incomplet. Aucun entraînement n’a été engagé.
