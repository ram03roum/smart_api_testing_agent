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
