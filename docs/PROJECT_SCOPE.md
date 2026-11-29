# Périmètre initial

## Objectif
Transformer une spécification OpenAPI en scénarios de tests API, exécuter ces scénarios et présenter des résultats vérifiables.

## Hors périmètre de la première version
- Tests de charge.
- Tests sur des API sans autorisation.
- Correction automatique du code de l'API.
- Exécution de code arbitraire généré par un LLM.

## Principe de sécurité
Les scénarios générés doivent être validés et exécutés dans un environnement contrôlé. Les opérations destructives (par exemple DELETE) doivent être limitées à des données de test.

## Tests de contrat Schemathesis

- Les tests Schemathesis ciblent le schéma OpenAPI exposé par l'application FastAPI.
- Les exécutions automatisées sont limitées aux environnements locaux ou de test.
- `POST /api/execute-tests` est exclu des tests générés afin d'éviter des appels réseau arbitraires vers des URL fournies par des clients.
- Les routes qui déclenchent des traitements LLM ou des fichiers uploadés ne doivent pas être utilisées comme surfaces de fuzzing par défaut.
- Toute augmentation de la couverture doit préserver les protections contre les opérations destructives, les appels externes non autorisés et les données sensibles.
