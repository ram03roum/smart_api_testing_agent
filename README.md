# Smart API Testing Agent

> Génère des scénarios de test depuis une spécification OpenAPI, les valide, puis les exécute sur une API autorisée.

Le projet comprend une API FastAPI et un tableau de bord web en HTML, CSS et JavaScript. La génération déterministe en Python fonctionne sans clé externe. Groq peut compléter les scénarios lorsque `GROQ_API_KEY` est configurée.

## Fonctionnalités

- Charge les spécifications OpenAPI en JSON, YAML ou YML, vérifie leur structure et refuse les références externes.
- Analyse les opérations, paramètres, corps de requête et réponses documentés.
- Génère des scénarios déterministes, puis demande au LLM des cas complémentaires si une clé Groq est disponible.
- Valide les scénarios générés et tente une correction LLM limitée pour les scénarios rejetés.
- Exécute les scénarios avec un garde-fou d’URL, un délai d’attente, des fixtures pour les paramètres de chemin et une autorisation explicite des méthodes destructives.
- Affiche les opérations, scénarios, résultats, taux de réussite et couverture des endpoints dans le tableau de bord.
- Lit le résumé de couverture Python produit par `pytest-cov` via `GET /api/code-coverage`.

## Prérequis

- Python 3.12
- Git
- Une API locale, de démonstration ou autorisée pour les tests d’exécution
- Une clé Groq uniquement si tu veux activer la génération complémentaire par IA

## Installation et lancement

Depuis PowerShell, à la racine du dépôt :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Ouvre `.env` et ajoute `GROQ_API_KEY` si tu souhaites utiliser Groq. Ne partage pas et ne committe pas ce fichier.

Lance ensuite le serveur :

```powershell
python -m uvicorn backend.app.main:app --reload
```

Ouvre le tableau de bord à [http://127.0.0.1:8000/](http://127.0.0.1:8000/) ou la documentation interactive de l’API à [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

## Utilisation

1. Charge un fichier `.json`, `.yaml` ou `.yml` contenant une spécification OpenAPI.
2. Analyse-la ou génère directement les scénarios.
3. Vérifie les scénarios proposés et les fixtures nécessaires.
4. Saisis l’URL de base d’une API autorisée. Les méthodes qui modifient les données restent bloquées tant que tu n’actives pas leur autorisation.
5. Exécute les scénarios et consulte les résultats dans le tableau de bord. Les scénarios et rapports peuvent être exportés en JSON.

Le fichier [examples/swagger.json](examples/swagger.json) sert d’exemple de spécification.

## API

| Méthode | Route | Description |
| --- | --- | --- |
| `GET` | `/health` | Vérifie que le serveur répond. |
| `POST` | `/api/analyze` | Analyse un fichier OpenAPI envoyé en multipart. |
| `POST` | `/api/generate-tests` | Génère, valide et sauvegarde les scénarios acceptés. |
| `POST` | `/api/execute-tests` | Exécute les scénarios sauvegardés contre une URL autorisée. |
| `GET` | `/api/latest-execution-report` | Renvoie le dernier rapport; répond `404` avant la première exécution. |
| `GET` | `/api/code-coverage` | Renvoie le résumé de couverture Python; répond `404` tant que `coverage.json` n’existe pas. |

### Fixtures et méthodes destructives

Les scénarios d’une route telle que `/pets/{petId}` peuvent nécessiter l’identifiant réel d’une ressource. Dans le champ **Fixtures**, fournis un objet JSON, par exemple :

```json
{"petId": 1}
```

Seules les méthodes `GET`, `HEAD` et `OPTIONS` sont autorisées par défaut. `POST`, `PUT`, `PATCH` et `DELETE` nécessitent la case d’autorisation dans l’interface, et l’URL de base doit également figurer dans `ALLOWED_BASE_URLS`.

## Configuration

Les paramètres locaux sont dans `.env`. Les valeurs sûres par défaut sont documentées dans [.env.example](.env.example).

`ALLOWED_BASE_URLS` est une liste d’URL séparées par des virgules. La comparaison inclut le schéma, l’hôte, le port et le chemin. Une URL doit correspondre exactement à une entrée; une variable définie mais vide n’autorise aucune cible.

## Tests et couverture

Installe les dépendances, active l’environnement virtuel, puis lance depuis la racine :

```powershell
python -m pytest -q
```

Les tests marqués `network` sont exclus par défaut. Ils peuvent contacter une API externe; ne les lance que sur une cible de test autorisée :

```powershell
python -m pytest -m network
```

Pour produire le résumé de couverture et les rapports HTML/XML/JSON :

```powershell
python -m pytest -q `
  --cov=backend.app `
  --cov-report=term-missing `
  --cov-report=xml:coverage.xml `
  --cov-report=html:htmlcov `
  --cov-report=json:coverage.json
```

Le rapport ligne par ligne mesure le code Python du backend. La couverture des endpoints affichée après génération est une mesure distincte : elle indique quelles opérations de l’API cible ont des scénarios générés. L’endpoint `/api/code-coverage` lit `coverage.json` à la racine du dépôt.

## GitHub Actions

Le workflow [tests.yml](.github/workflows/tests.yml) se lance à chaque `push` et `pull_request`. Il installe Python 3.12 et les dépendances, exécute pytest avec la mesure de couverture, puis conserve les rapports comme artefact `coverage-reports` dans le run Actions.

Le dépôt n’impose pas encore de seuil de couverture bloquant. La présentation mentionne un objectif de 80 %, tandis que le niveau annoncé est d’environ 70 %; il faut confirmer le niveau de départ avec le rapport CI avant d’activer ce seuil.

## Sécurité et limites

- N’exécute les tests que contre une API locale, de démonstration ou explicitement autorisée.
- Les références OpenAPI externes et les URL de base non autorisées sont refusées.
- Les méthodes destructives sont désactivées par défaut. Ne les autorise que sur des données de test.
- Le LLM produit des données de scénario; le projet n’exécute pas de code Python généré par le LLM.
- Schemathesis teste le contrat de l’application FastAPI en mémoire. La route `/api/execute-tests` est exclue afin d’éviter des appels réseau arbitraires.
- La couverture de réponse détaillée, les tests de charge et l’exécution sur des API de production ne font pas partie du périmètre.

## Structure du dépôt

```text
backend/app/parser/       Chargement, validation et extraction OpenAPI
backend/app/generator/    Génération Python, génération LLM et validation
backend/app/executor/     Exécution HTTP et sauvegarde des scénarios/rapports
backend/app/security.py   Contrôle des URL de base autorisées
backend/tests/            Tests unitaires, d’intégration et de contrat
frontend/index.html       Tableau de bord web
examples/                 Spécifications et exemples de résultats
docs/                     Périmètre du projet
.github/workflows/        Pipeline GitHub Actions
```
