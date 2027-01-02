# MAINTiDOC — Étape 3

## Verdict

**95 % — validation locale, raccordement industriel non réalisé.** Estimation de couverture sur cinq groupes de 20 points. LangGraph et persistance 20, MCP 20, approbation et sécurité locale 20, API et interface locale 20, intégration industrielle 15. Les cinq derniers points nécessitent un fournisseur d’identité et un système de maintenance réels, leur raccordement et une recette sur site. Ce pourcentage ne mesure pas la disponibilité en production.

## Architecture

Streamlit transmet le jeton Bearer à FastAPI. Le fournisseur résout l’identité côté serveur. Les rôles, permissions et ACL sont relus avant les opérations de maintenance. Le graphe identifie l’équipement, consulte historique et tickets par MCP, récupère les documents autorisés, prépare le brouillon puis s’interrompt. La décision humaine est liée au propriétaire et à l’empreinte du contenu affiché. Un refus termine le parcours. Après approbation, un jeton HMAC expirant et à usage unique autorise la création.

Le client MCP lance le serveur stdio local. Les outils sont `get_equipment_history`, `get_open_tickets` et `create_ticket`. Le processus parent est une frontière de confiance. Ne pas exposer ce transport directement sur le réseau. Les points de contrôle LangGraph sont conservés dans `MAINT_WORKFLOW_DB_PATH`. Le registre de maintenance, les jetons consommés et le journal utilisent `MAINT_DB_PATH`. Un seul processus API est recommandé pour cette installation locale.

## Identité et autorisation

`identity_provider.py` expose un contrat d’authentification et de résolution des identités. Le fournisseur `demo` conserve les comptes fictifs. Le fournisseur `configured` lit `MAINT_IDENTITIES_JSON` côté serveur, avec pour chaque identifiant un rôle, une liste de permissions et une liste `equipment_ids`. Les permissions reconnues sont `maintenance:read`, `maintenance:approve` et `maintenance:create`. Les rôles restent soumis aux niveaux définis dans `roles.py`. `MAINT_API_TOKENS` associe les jetons opaques à des identifiants ou à des objets contenant `user_id` et `expires_at` en secondes Unix. Les jetons doivent avoir au moins 32 caractères ASCII. Un rôle envoyé par le client ne confère aucun droit.

Un fournisseur externe peut implémenter le protocole et être enregistré par un module serveur approuvé via `MAINT_ADAPTER_MODULE`. Sa méthode d’authentification doit vérifier les jetons auprès de l’autorité choisie, notamment signature, émetteur, audience et expiration. Le fournisseur configuré local ne constitue pas une intégration OIDC. Protéger les variables, fichiers SQLite et secrets HMAC par les contrôles d’accès du système. Les paramètres d’identité doivent être cohérents dans les processus API et MCP.

## Maintenance industrielle

`maintenance_backend.py` conserve le simulateur par défaut. Un connecteur industriel de confiance peut être enregistré au démarrage avec `register_industrial_backend`, puis sélectionné par `MAINT_BACKEND`. Le module approuvé indiqué par `MAINT_ADAPTER_MODULE` est chargé dans chaque processus. Aucun connecteur externe n’est fourni ni activé.

Le contrat impose des délais bornés et une clé d’idempotence stable. La passerelle contrôle les droits et l’approbation, consomme le jeton et réserve la clé dans SQLite avant l’appel distant. Le connecteur doit appliquer cette clé côté système distant, y compris après une réponse perdue. Une nouvelle approbation peut reprendre une opération incertaine avec la même clé. La réponse est validée et les erreurs sont journalisées sans contenu du ticket. Le délai est transmis au connecteur, qui doit effectivement le respecter. Tester ce contrat sur le système cible avant déploiement.

## Validation

Les tests de sécurité couvrent notamment les refus de rôle et d’ACL, l’identité du propriétaire, l’empreinte, l’expiration, le rejeu, les doubles demandes et la reprise HTTP avec SQLite. Les nouveaux tests utilisent un connecteur fictif pour les erreurs, la validation des réponses et la reprise après délai dépassé.

Dans Chrome, le parcours local a été exécuté avec Streamlit, FastAPI, LangGraph et MCP réels, une base de maintenance temporaire et des comptes fictifs. Un brouillon C-310 a été affiché puis approuvé explicitement, et le résultat « Ticket n°2 créé. » a été affiché. Le visiteur a reçu HTTP 403 et le jeton expiré HTTP 401. La recherche documentaire de ce parcours navigateur utilisait une fixture temporaire sans passages. Le rendu d’une question et la réponse d’abstention ont été observés. La pertinence RAG réelle n’a pas été validée par ce test navigateur. Le premier essai avec l’API complète a échoué après arrêt du processus, sans cause confirmée.

Les commandes de reproduction figurent dans [GUIDE_DEMONSTRATION.md](GUIDE_DEMONSTRATION.md). Aucun ticket industriel, fournisseur externe ou index PostgreSQL n’a été modifié.

### Résultats des commandes

- Suite unitaire existante et `test_enterprise_adapters` — 72 tests réussis, dont 4 nouveaux tests d’adaptateurs.
- `test_mcp.py` — 18/18 contrôles réussis.
- `test_workflow.py` — 26/26 contrôles réussis.
- `test_maintenance.py` — 31/31 contrôles réussis après actualisation d’une assertion ancienne qui attendait la réutilisation d’un jeton. Le contrôle exige désormais le refus `token_reused`, conformément à la règle à usage unique.
- `pip check` — No broken requirements found.
- Compilation en mémoire des 44 fichiers Python à la racine réussie.
- `git diff --check` — code retour 0, avertissement de conversion LF/CRLF pour README.md.

Les fichiers de cette intervention sont `identity_provider.py`, `adapter_bootstrap.py`, `maintenance_backend.py`, `maintenance_core.py`, `api.py`, `workflow.py`, `mcp_server.py`, `test_enterprise_adapters.py`, `test_maintenance.py`, ce rapport et le guide. Aucun changement aux dépendances n’a été nécessaire.

| Critère | Statut | Preuve |
|---|---|---|
| Authentification | VALIDÉ localement | Bearer, refus 401 et 403 |
| Identité | PARTIEL | Fournisseurs démo et configuré, identité externe non raccordée |
| ACL | VALIDÉ localement | Tests de refus par équipement |
| LangGraph | VALIDÉ localement | Tests de pause et reprise |
| MCP client | VALIDÉ localement | Tests client et transport stdio |
| MCP server | VALIDÉ localement | Suite MCP |
| Approbation humaine | VALIDÉ localement | Brouillon et décision dans Chrome |
| Jetons à usage unique | VALIDÉ localement | Tests expiration, contenu et rejeu |
| Persistance SQLite | VALIDÉ localement | Tests sur fichiers temporaires |
| Reprise après redémarrage | VALIDÉ localement | Test HTTP avec deux processus API |
| Adaptateur industriel | PARTIEL | Contrat et connecteur fictif testés |
| Streamlit / FastAPI | VALIDÉ localement | Approbation et refus dans Chrome avec recherche simulée |
| Test navigateur | PARTIEL | Parcours maintenance réel, recherche documentaire simulée |
| Tests de sécurité | VALIDÉ localement | Suites MCP, workflow et adaptateurs |
| Non-régression | VALIDÉ localement | Suites et contrôles décrits dans le guide |

## Limites

Un fournisseur d’identité d’entreprise, un connecteur industriel, leurs secrets et une recette réelle restent nécessaires. L’interface conserve un sélecteur de rôle de démonstration. Le serveur vérifie le rôle contre l’identité authentifiée. Ne pas utiliser les secrets ni les comptes de démonstration en production.
