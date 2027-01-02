# MAINTiDOC — Validation finale de l’étape 1

## Périmètre

Lecture de `RAPPORT_FINAL_ETAPE_1.md` et vérifications complémentaires. Aucun code, index ou conteneur modifié. Aucun modèle téléchargé. Les essais applicatifs ont désactivé le reranking et utilisé PostgreSQL en lecture seule avec la création automatique du stockage désactivée.

## OCR réel

Un PDF temporaire a été créé avec une page constituée uniquement d’une image du texte « Maintenance pump pressure 42 bar ». L’extraction native renvoie une chaîne vide. L’appel OCR réel de PyMuPDF a échoué avec « No tessdata specified and Tesseract is not installed ».

Tesseract n’a pas été trouvé dans le PATH ni aux emplacements Windows usuels examinés. Les données linguistiques ne sont pas disponibles pour PyMuPDF. Le texte OCR et ses métadonnées ne sont donc pas validés. La page de test était la page 1. Le répertoire temporaire a été nettoyé à la fin de l’essai.

## Streamlit

Le démarrage du script a été testé avec `streamlit.testing.v1.AppTest`. Il s’agit d’une exécution de l’interface par le banc de test, sans contrôle visuel dans un navigateur.

| Essai | Résultat |
|---|---|
| Démarrage | Aucun élément d’exception ni erreur affichée, champ de question présent. |
| Question réelle sur la pompe P-200 | Réponse de 40 m3/h avec `manuel_pompe_p200.pdf v1.0 p.1` et `p.2` dans les badges générés. BGE-M3, PostgreSQL et Ollama réels. |
| Question « OK » | Réponse « Information absente. » avec une citation de `testMain.pdf`, page 6. L’absence d’information n’a pas été reconnue comme abstention. |
| Erreur simulée | Une exception injectée à la place de la génération apparaît comme « Erreur : erreur simulee » dans la conversation. |

Le rendu visuel des badges et les interactions dans un navigateur restent non vérifiés. Aucun ticket ni téléversement n’a été déclenché.

## Contrôle d’accès documentaire

NON VÉRIFIÉ. Aucun test ni validation de conformité des contrôles d’accès n’a été réalisé pendant cette intervention. Les résultats fonctionnels ne permettent pas de conclure à l’exclusion de documents non autorisés.

## Persistance PGVector

Le manifeste Compose déclare `pgdata:/var/lib/postgresql/data`. La consultation des montages du conteneur `projetag-db-1` a confirmé un volume Docker local nommé `projetag_pgdata` monté à cet emplacement. PostgreSQL 16.16 indique le même répertoire de données.

Une lecture seule a compté 43 passages et 5 images. Le montage persistant est confirmé par inspection. La conservation après redémarrage reste non vérifiée. Aucun redémarrage, migration ou réindexation n’a été effectué.

## API

Les routes ont été appelées avec le client ASGI FastAPI, avec les services réels pour la question documentaire. Aucun serveur réseau FastAPI indépendant n’a été lancé.

| Requête | Résultat |
|---|---|
| `GET /health` | 200, `{"status":"ok"}`. Cet endpoint ne vérifie pas les services externes. |
| `POST /ask` sur le débit de P-200 | 200, réponse 40 m3/h, citations pages 1 et 2 du manuel. |
| `POST /ask` avec « OK » | 200, demande de précision, aucune citation. |
| `POST /ask` sur la capitale du royaume fictif ZYX-9999 | 200, « Les passages retrouvés ne suffisent pas pour répondre avec une référence documentaire. », aucune citation. |

## Problèmes restants

- OCR réel bloqué par l’absence de Tesseract et de données linguistiques accessibles.
- Une formulation d’abstention a été présentée avec une citation lors de l’essai Streamlit.
- Contrôle d’accès documentaire non vérifié.
- Persistance après redémarrage et rendu navigateur non vérifiés.
- Qdrant reste demandé dans le cahier des charges, alors que le projet utilise PGVector.

## Statut des livrables

| Livrable | Statut | Justification |
|---|---|---|
| L1.1 | CONFORME | Documentation existante, selon le rapport précédent. |
| L1.2 | PARTIEL | Extraction et métadonnées testées précédemment, OCR réel bloqué. |
| L1.3 | PARTIEL | PGVector et montage confirmés, écart Qdrant et redémarrage non validé. |
| L1.4 | PARTIEL | Routes et réponse réelle réussies, limite d’abstention observée. |
| L1.5 | PARTIEL | Parcours Streamlit exécuté avec AppTest, rendu navigateur non vérifié. |
| L1.6 | PARTIEL | 28 tests fonctionnels réussis selon le rapport précédent, contrôle d’accès non vérifié. |

## Verdict

**Étape 1 non terminée.** Les essais fonctionnels réels ont abouti pour la question documentaire et les routes API. Les points non validés ci-dessus empêchent de conclure à la conformité complète. Aucune étape suivante n’a été engagée.
