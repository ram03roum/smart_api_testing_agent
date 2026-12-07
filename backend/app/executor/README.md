# Test Executor

L'endpoint `POST /api/execute-tests` lit `generated/scenarios.json`, le fichier
produit par `/api/generate-tests`, et exécute les scénarios contenant `method`
et `path`. Fournis l'URL de base de l'API à tester dans le corps JSON :

```json
{
  "base_url": "https://petstore3.swagger.io/api/v3",
  "allow_destructive": false
}
```

L'URL doit figurer dans `ALLOWED_BASE_URLS` (voir `.env.example`), sinon la
réponse est `403`. Avec `allow_destructive` à `false` (valeur par défaut), les
scénarios POST, PUT, PATCH et DELETE sont marqués `SKIPPED`. Les redirections ne
sont pas suivies. L'appel direct depuis Python ne vérifie pas la liste d'URL,
mais ignore aussi les méthodes d'écriture par défaut. Pour les autoriser dans
un script, passe `allow_destructive=True` à `execute_scenarios` ou
`execute_scenarios_from_file`.

Le générateur écrit `expected_status_candidates`, `headers` et `json_body` pour
les scénarios Python comme LLM. L'exécuteur accepte aussi `expected_status` et
`expected_statuses` pour les anciens fichiers. Un scénario sans `method` ou
`path`, ou avec un paramètre de chemin sans valeur, est marqué `SKIPPED` avec
une raison explicite. Un scénario sans statut attendu est également ignoré
avant tout appel réseau. Les scénarios positifs utilisant un identifiant de
chemin synthétique sans exemple/default/enum OpenAPI sont marqués comme
nécessitant une fixture et ignorés tant qu'aucune donnée de test n'est fournie.
Le rapport contient un statut `PASS`, `FAIL`, `ERROR` ou `SKIPPED` par scénario.
Chaque résultat détaille l'opération, le statut HTTP attendu et reçu, le temps
de réponse, le type et le corps de la réponse, ainsi que la raison d'un échec,
d'une erreur ou d'un scénario ignoré. Le résumé agrège les quatre statuts :

```json
{
  "total": 1,
  "summary": {
    "PASS": 1,
    "FAIL": 0,
    "ERROR": 0,
    "SKIPPED": 0
  },
  "results": [
    {
      "id": "TC-1-01",
      "status": "PASS",
      "expected_statuses": [200],
      "actual_status": 200,
      "response_time_ms": 34.2,
      "url": "https://example.test/pet"
    }
  ]
}
```

Pour appeler le même exécuteur depuis Python :

```python
from backend.app.executor.api_executor import execute_scenarios_from_file

results = execute_scenarios_from_file("https://petstore3.swagger.io/api/v3")
```
