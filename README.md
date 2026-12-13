# Smart API Testing Agent

Smart API Testing Agent est une application web locale qui aide à analyser une
API décrite par une spécification OpenAPI/Swagger, à générer des scénarios de
test et à les exécuter contre une API autorisée. Elle combine une génération
déterministe en Python avec un complément optionnel par LLM, puis contrôle les
scénarios avant de les enregistrer.

L'interface présente les endpoints détectés, les scénarios générés et les
résultats d'exécution. Une API REST FastAPI est également disponible pour
automatiser le flux ou intégrer l'application à d'autres outils.

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Prérequis](#prérequis)
- [Installation](#installation)
- [Configuration](#configuration)
- [Lancement](#lancement)
- [Utilisation](#utilisation)
- [API HTTP](#api-http)
- [Tests et validation](#tests-et-validation)
- [Structure du projet](#structure-du-projet)
- [Sécurité et limites](#sécurité-et-limites)

## Fonctionnalités

- Import de spécifications OpenAPI en JSON, YAML ou YML.
- Validation de la spécification et extraction des opérations HTTP.
- Génération de scénarios positifs et négatifs à partir des paramètres et des
  schémas décrits dans OpenAPI.
- Génération complémentaire optionnelle avec Groq pour explorer les objectifs
  que les scénarios déterministes ne couvrent pas.
- Validation des scénarios générés avant leur sauvegarde.
- Exécution des scénarios avec comparaison entre les statuts HTTP attendus et
  reçus.
- Tableau de bord pour consulter les endpoints, scénarios, résultats et
  statistiques.
- Vérification de contrat avec Schemathesis.

Le LLM est facultatif : sans `GROQ_API_KEY`, la génération Python reste
disponible et les scénarios valides produits par celle-ci sont conservés.

## Prérequis

- Python 3.12
- Git
- PowerShell sous Windows, ou un terminal sous macOS/Linux
- Une clé Groq uniquement si la génération complémentaire par LLM est souhaitée

## Installation

Depuis la racine du dépôt, créez un environnement virtuel et installez les
dépendances.

### Windows — PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Si PowerShell empêche l'activation dans le terminal courant :

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### macOS et Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Configuration

### Utilisation sans LLM

Aucune clé n'est requise pour lancer l'application et utiliser la génération
déterministe Python.

### Génération complémentaire avec Groq

Définissez la clé dans le terminal avant de démarrer le serveur. Sous
PowerShell :

```powershell
$env:GROQ_API_KEY = "votre-cle-groq"
```

Le modèle par défaut est `llama-3.3-70b-versatile`. Pour utiliser un autre
modèle pris en charge par votre compte Groq :

```powershell
$env:GROQ_MODEL = "nom-du-modele"
```

Vous pouvez aussi créer un fichier `.env` à la racine du projet :

```dotenv
GROQ_API_KEY=votre-cle-groq
```

Ne partagez pas ce fichier et ne commitez jamais une clé API.

### URL autorisées pour l'exécution

L'endpoint d'exécution n'appelle que les URL présentes dans
`ALLOWED_BASE_URLS`. Par défaut, la liste comprend :

- `http://127.0.0.1:8000`
- `http://localhost:8000`
- `https://petstore3.swagger.io/api/v3`

Pour autoriser une autre cible, définissez la liste séparée par des virgules
avant de démarrer l'application. Par exemple :

```powershell
$env:ALLOWED_BASE_URLS = "http://127.0.0.1:8000,https://petstore3.swagger.io/api/v3,https://mon-api-de-test.example/api"
```

La comparaison tient compte du protocole, de l'hôte, du port et du chemin de
base. Définir `ALLOWED_BASE_URLS` à une chaîne vide n'autorise aucune cible.

## Lancement

À la racine du dépôt, avec l'environnement virtuel activé :

```powershell
python -m uvicorn backend.app.main:app --reload
```

L'application est alors accessible ici :

- Tableau de bord : <http://127.0.0.1:8000/>
- Documentation interactive de l'API : <http://127.0.0.1:8000/docs>
- Documentation ReDoc : <http://127.0.0.1:8000/redoc>
- Schéma OpenAPI du backend : <http://127.0.0.1:8000/openapi.json>
- Vérification de disponibilité : <http://127.0.0.1:8000/health>

Arrêtez le serveur avec `Ctrl+C`.

## Utilisation

### Depuis le tableau de bord

1. Ouvrez <http://127.0.0.1:8000/>.
2. Sélectionnez une spécification `.json`, `.yaml` ou `.yml`.
3. Cliquez sur **Analyser** pour afficher les informations et endpoints, ou
   sur **Générer les tests** pour créer et sauvegarder les scénarios.
4. Saisissez l'URL de base de l'API cible. Cette URL doit être autorisée dans
   `ALLOWED_BASE_URLS`.
5. Si un scénario nécessite l'identifiant d'une ressource existante, renseignez
   les fixtures au format JSON, par exemple `{"petId": 1}`.
6. Cliquez sur **Exécuter les tests**. Les résultats sont affichés dans les
   onglets du tableau de bord.

Les méthodes `POST`, `PUT`, `PATCH` et `DELETE` sont ignorées par défaut.
N'activez **Autoriser POST, PUT, PATCH et DELETE** que si la cible est un
environnement de test prévu à cet effet.

### Vérifier une spécification depuis le terminal

Le parseur peut être lancé indépendamment du serveur :

```powershell
python -m backend.app.parser.openapi_parser examples/swagger.json
```

Il affiche le titre, la version OpenAPI et les opérations détectées. Les
références vers des fichiers ou des URL externes sont refusées ; les références
internes à la spécification sont prises en charge.

### Générer les scénarios via HTTP

Exemple PowerShell avec le fichier fourni dans `examples/` :

```powershell
curl.exe -F 'file=@examples/swagger.json' http://127.0.0.1:8000/api/generate-tests
```

Les scénarios validés sont enregistrés dans `generated/scenarios.json`. Une
nouvelle génération remplace ce fichier.

`POST /api/execute-tests` n'appelle que les URL listées dans `ALLOWED_BASE_URLS`
(voir la section [Configuration](#configuration)). Les méthodes POST, PUT,
PATCH et DELETE sont ignorées sauf si la requête contient
`"allow_destructive": true`.

Dans le tableau de bord, coche « Autoriser POST, PUT, PATCH et DELETE » seulement
si l'API cible est un environnement de test prévu à cet effet. Pour les routes
qui utilisent des identifiants de ressources existantes, indique les valeurs
connues dans le champ fixtures, au format JSON, par exemple `{"petId": 1}`.
L'exécuteur tente aussi de découvrir les identifiants et valeurs de tableau à
partir des réponses GET déjà réussies pendant la campagne. Les fixtures
manuelles remplacent les valeurs générées uniquement dans les scénarios qui
les réclament; les cas négatifs conservent leurs valeurs invalides.

### Évaluer la qualité et le temps

- **Validation** : taux d'acceptation LLM, rejets Python/LLM avant et après
  correction, scénarios récupérés et erreurs du LLM. Les rejets mesurent la
  conformité au contrat OpenAPI, pas la qualité métier complète.
- **Exécution** : taux `PASS`, `FAIL`, `ERROR` et `SKIPPED` séparés. Le taux de
  réussite est `PASS / (total - SKIPPED)`; les échecs API et les erreurs
  d'exécution ne sont donc pas confondus. La durée de campagne et le temps
  moyen par requête sont mesurés automatiquement.
- **Temps gagné** : dans l'onglet Validation, saisis le temps manuel moyen
  réellement mesuré par scénario. L'interface compare `nombre de scénarios
  acceptés × temps manuel moyen` à la durée de génération et validation. Le
  résultat est une estimation basée sur cette référence manuelle, conservée
  dans l'historique local du navigateur.
- **Couverture du code** : l'onglet pytest-cov indique quelles lignes du
  backend ont été exécutées; ce n'est pas une mesure de qualité des scénarios
  API générés.

Pour analyser sans lancer la génération :

```powershell
curl.exe -F 'file=@examples/swagger.json' http://127.0.0.1:8000/api/analyze
```

### Vérifier le contrat avec Schemathesis

[Schemathesis](https://schemathesis.readthedocs.io/) génère des requêtes à partir
du contrat OpenAPI et vérifie les réponses (pas d'erreur 5xx, code et contenu
conformes au schéma).

La configuration est dans `schemathesis.toml` et les tests sont dans
`backend/tests/test_schemathesis.py`. Cette intégration :

- charge l'application FastAPI directement en mémoire via ASGI;
- désactive `POST /api/execute-tests` pour éviter les requêtes externes;
- désactive les vérifications de positivité sur les routes qui utilisent un
  fichier uploadé ou le LLM;
- impose un timeout de requête de 10 secondes.

### Exécuter les scénarios via HTTP

Après la génération, l'endpoint suivant charge `generated/scenarios.json` et
exécute les scénarios contre l'URL indiquée :

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/execute-tests `
  -H "Content-Type: application/json" `
  -d '{"base_url":"https://petstore3.swagger.io/api/v3","allow_destructive":false,"path_param_fixtures":{}}'
```

Les valeurs connues des paramètres de chemin peuvent être fournies dans
`path_param_fixtures`, par exemple `{"petId": 1}`. Utilisez des identifiants
réellement présents sur l'API de test ; une valeur inventée peut faire ignorer
le scénario ou produire une réponse inattendue.

Le rapport de la dernière exécution est aussi disponible via
`GET /api/latest-execution-report`. Cet endpoint renvoie `404` tant qu'aucune
exécution n'a encore produit de rapport.

## API HTTP

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/health` | Vérifie que le backend répond. |
| `POST` | `/api/analyze` | Analyse un fichier OpenAPI envoyé dans le champ multipart `file`. |
| `POST` | `/api/generate-tests` | Génère, valide et sauvegarde des scénarios depuis le champ `file`. |
| `POST` | `/api/execute-tests` | Exécute les scénarios enregistrés contre une URL autorisée. |
| `GET` | `/api/latest-execution-report` | Retourne le rapport de la dernière exécution. |
| `GET` | `/api/code-coverage` | Retourne les mesures du dernier rapport `coverage.json`. |
| `GET` | `/coverage-report/` | Affiche le rapport HTML de couverture s'il a été généré. |

Le corps JSON de `/api/execute-tests` accepte :

```json
{
  "base_url": "https://petstore3.swagger.io/api/v3",
  "allow_destructive": false,
  "path_param_fixtures": {
    "petId": 1
  }
}
```

`allow_destructive` vaut `false` par défaut. `path_param_fixtures` est facultatif
et associe les noms des paramètres de chemin à des identifiants de ressources
connus.

## Tests et validation

Lancez les tests automatisés hors réseau depuis la racine du dépôt :

```powershell
python -m pytest -q
```

Les tests marqués `network`, qui appellent une API externe, sont exclus par
défaut dans `pytest.ini`. Pour les lancer explicitement :

```powershell
python -m pytest -m network
```

Le contrat du backend peut être vérifié directement en mémoire via ASGI :

```powershell
python -m pytest backend/tests/test_schemathesis.py -q
```

Pour lancer Schemathesis contre le backend démarré localement :

```powershell
schemathesis run http://127.0.0.1:8000/openapi.json --config-file schemathesis.toml
```

La configuration se trouve dans `schemathesis.toml`. Elle fixe un délai
d'attente de 10 secondes, désactive l'exécution récursive de
`/api/execute-tests` et adapte les vérifications des routes qui reçoivent un
fichier ou utilisent le LLM.

### Couverture du code

L'onglet **Couverture du code** lit `coverage.json` et peut ouvrir le rapport
HTML généré dans `htmlcov/`. `pytest-cov` est une dépendance optionnelle, non
incluse dans `requirements.txt`. Pour générer les rapports :

```powershell
python -m pip install pytest-cov
python -m pytest --cov=backend --cov-report=json --cov-report=html
```

Cette couverture mesure les lignes du backend exécutées par pytest, pas la
qualité fonctionnelle ni la couverture des scénarios API.

La CI GitHub Actions installe les dépendances sous Python 3.12 et exécute
`python -m pytest -q` à chaque push et pull request.

## Structure du projet

```text
backend/
  app/
    main.py                 API FastAPI et orchestration du flux
    security.py             Liste d'autorisation des URL cibles
    parser/                 Chargement et extraction OpenAPI
    generator/              Générateurs et validation des scénarios
    executor/               Sauvegarde, exécution et rapport des tests
    analyzer/               Espace réservé aux évolutions de l'analyse
    agent/                  Espace réservé aux évolutions d'orchestration
  tests/                    Tests unitaires, intégration et contrat
frontend/
  index.html                Tableau de bord web servi par FastAPI
examples/                   Spécifications OpenAPI d'exemple
generated/
  scenarios.json            Derniers scénarios générés
  latest-execution-report.json
                            Rapport de la dernière exécution
docs/                       Documentation et livrables du projet
requirements.txt            Dépendances Python
pytest.ini                  Configuration des tests pytest
schemathesis.toml           Configuration des tests de contrat
```

Les dossiers `analyzer/` et `agent/` sont présents pour les évolutions futures ;
le flux actuellement disponible est géré par FastAPI, les modules du parseur,
du générateur et de l'exécuteur.

## Sécurité et limites

- Exécutez les tests uniquement contre une API locale, de démonstration ou
  explicitement autorisée.
- L'API bloque toute URL absente de `ALLOWED_BASE_URLS`.
- Les redirections HTTP ne sont pas suivies par l'exécuteur.
- Les méthodes pouvant modifier des données (`POST`, `PUT`, `PATCH`, `DELETE`)
  sont désactivées par défaut et nécessitent une confirmation explicite.
- Les identifiants synthétiques ne garantissent pas qu'une ressource existe :
  fournissez des fixtures réelles pour tester ces routes.
- Les références OpenAPI externes ne sont pas chargées.
- N'effectuez pas de tests destructifs, de charge ou de volume sur un service
  de production.
