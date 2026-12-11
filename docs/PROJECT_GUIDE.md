# Smart API Testing Agent

## Dossier technique, architecture et mode d'emploi

**Version documentaire :** 7 décembre 2026  
**Périmètre :** état du code présent dans le dépôt au moment de la rédaction.

## 1. Résumé

Smart API Testing Agent est une application web locale qui transforme une
spécification OpenAPI/Swagger en scénarios de tests API structurés, les valide
par rapport au contrat, puis peut les exécuter contre une API autorisée. Une
interface web affiche les opérations, les scénarios, les résultats et plusieurs
indicateurs.

Le pipeline combine :

1. une génération déterministe en Python ;
2. un complément optionnel par Groq lorsque le contrat laisse des objectifs de
   test non couverts ;
3. une validation des scénarios avant leur conservation ;
4. un exécuteur HTTP avec garde-fous contre les URL non autorisées et les
   opérations destructives involontaires.

Le projet n'exécute pas de code Python produit par le LLM et ne corrige pas le
code de l'API testée. Les scénarios sont des données JSON.

## 2. Périmètre fonctionnel

### Inclus

- Import de spécifications OpenAPI en JSON, YAML ou YML.
- Vérification du document et extraction des opérations HTTP.
- Génération de cas positifs, négatifs et de limites.
- Génération LLM facultative et réparation ciblée des scénarios LLM rejetés.
- Exécution HTTP avec résultats `PASS`, `FAIL`, `ERROR` ou `SKIPPED`.
- Tableau de bord, historique local au navigateur et export JSON.
- Tests unitaires et tests de contrat Schemathesis dans la CI.
- Affichage optionnel de la couverture de lignes Python via pytest-cov.

### Hors périmètre ou non implémenté comme module dédié

- Tests de charge et tests contre une API sans autorisation.
- Modification automatique de l'API testée.
- Agent LangGraph autonome : le dossier `backend/app/agent/` est un espace
  réservé, pas un orchestrateur actif.
- Analyseur métier séparé : `backend/app/analyzer/` est également réservé.
  Les compteurs de campagne sont actuellement calculés dans l'exécuteur et
  l'interface.
- Base de données : les scénarios et le dernier rapport sont des fichiers JSON ;
  l'historique de l'interface est conservé dans le `localStorage` du navigateur.

## 3. Architecture

Le diagramme montre les composants présents et les échanges principaux. La
partie GitHub Actions est indépendante de la campagne d'essais API.

![Diagramme de composants et architecture](PROJECT_ARCHITECTURE.svg)

### Cas d'utilisation

![Diagramme de cas d'utilisation](PROJECT_USE_CASES.svg)

### Organisation des fichiers

| Chemin | Responsabilité |
|---|---|
| `backend/app/main.py` | Application FastAPI, endpoints, orchestration analyse/génération/exécution, compteurs de génération et endpoints de couverture. |
| `backend/app/parser/openapi_parser.py` | Chargement JSON/YAML, refus des références externes, validation OpenAPI, extraction des opérations et résolution des schémas locaux. |
| `backend/app/generator/test_data_generator.py` | Valeurs compatibles avec les schémas : types, formats, enums, limites, tableaux et objets. |
| `backend/app/generator/scenario_generator.py` | Scénarios Python déterministes, objectifs LLM, statuts attendus et normalisation/déduplication. |
| `backend/app/generator/scenario_validator.py` | Validation des cas et des violations de schéma ; rapports de rejet et codes d'erreur. |
| `backend/app/generator/llm_scenario_generator.py` | Appel optionnel à Groq et décodage de sa réponse JSON. |
| `backend/app/executor/api_executor.py` | Requêtes HTTP, sécurité d'exécution, fixtures, compteurs et rapports. |
| `backend/app/security.py` | Liste d'autorisation exacte pour les URL cibles. |
| `backend/app/config.py` | Chemins du dépôt et du dossier d'exemples. |
| `frontend/index.html` | Interface navigateur en HTML, CSS et JavaScript natifs. |
| `backend/tests/` | Tests unitaires, tests API en mémoire, tests de sécurité et tests de contrat. |
| `.github/workflows/tests.yml` | Pipeline GitHub Actions sur push et pull request. |
| `generated/scenarios.json` | Scénarios validés destinés à la dernière campagne. |
| `generated/latest-execution-report.json` | Dernier rapport de campagne produit par l'endpoint d'exécution. |

## 4. Workflows applicatifs

### 4.1 Analyser une spécification

1. L'utilisateur choisit un fichier `.json`, `.yaml` ou `.yml`.
2. L'interface l'envoie à `POST /api/analyze` en multipart.
3. Le parseur charge le document et refuse les `$ref`, `$dynamicRef` ou
   `$recursiveRef` qui pointent vers une URL ou un fichier externe.
4. Le document OpenAPI est validé, puis ses opérations et principaux paramètres
   sont extraits.
5. L'interface affiche le titre, la version et les routes détectées.

### 4.2 Générer et valider les scénarios

![Séquence UML de génération](PROJECT_GENERATION_SEQUENCE.svg)

1. `POST /api/generate-tests` reçoit la spécification.
2. Le parseur valide le contrat et extrait les opérations.
3. Le générateur Python crée des scénarios déterministes à partir des réponses,
   paramètres, contraintes et corps documentés.
4. Le validateur Python conserve les cas acceptés et détaille les rejets.
5. Le plan d'objectifs compare les cas Python aux objectifs contractuels
   manquants.
6. Si un complément est pertinent, le générateur interroge Groq. La clé est
   lue dans `GROQ_API_KEY`; le modèle par défaut est
   `llama-3.3-70b-versatile`, remplaçable par `GROQ_MODEL`.
7. Les scénarios LLM reçoivent leurs méthodes, chemins et statuts attendus
   depuis le contrat, puis sont validés. Les cas rejetés peuvent être soumis
   une fois à une demande de réparation ciblée.
8. Les réponses trop longues, JSON invalides, erreurs de validation ou limites
   de débit sont enregistrés dans le résumé. Un `429` peut être retenté une
   seule fois si le délai `Retry-After` est exploitable et ne dépasse pas
   15 secondes.
9. Les scénarios acceptés sont normalisés, dédupliqués et enregistrés dans
   `generated/scenarios.json`.

L'absence de clé Groq ou une erreur du fournisseur ne supprime pas les
scénarios Python : le détail apparaît dans le résumé de génération.

### 4.3 Exécuter une campagne

![Séquence UML d'exécution](PROJECT_EXECUTION_SEQUENCE.svg)

1. `POST /api/execute-tests` reçoit l'URL de base et charge
   `generated/scenarios.json`.
2. `ALLOWED_BASE_URLS` est contrôlé avec une correspondance exacte du schéma,
   de l'hôte, du port et du chemin. Une URL refusée reçoit `403`.
3. Avant la requête réseau, l'exécuteur vérifie les champs, les statuts attendus,
   les fixtures de chemin et les règles de méthode.
4. `GET`, `HEAD` et `OPTIONS` sont les seules méthodes autorisées par défaut.
   `POST`, `PUT`, `PATCH` et `DELETE` deviennent `SKIPPED` sans
   `allow_destructive: true`. L'appel récursif à `/api/execute-tests` reste
   interdit.
5. Les redirections HTTP ne sont pas suivies. La campagne utilise une session
   HTTP partagée et un délai d'attente par défaut de 15 secondes.
6. Les réponses sont comparées aux statuts attendus tirés du contrat :
   - `PASS` : statut reçu attendu ;
   - `FAIL` : réponse reçue, mais statut non attendu ;
   - `ERROR` : erreur de transport ou d'exécution ;
   - `SKIPPED` : requête volontairement non envoyée ou données nécessaires
     manquantes.
7. Après une réponse GET positive, certains identifiants et valeurs de listes
   peuvent être découverts pour de futurs scénarios de la même ressource.
   Une fixture manuelle peut être fournie dans `path_param_fixtures`.
8. Le rapport détaillé est retourné et enregistré dans
   `generated/latest-execution-report.json`.

**Important :** l'allowlist est appliquée par l'endpoint HTTP FastAPI.
L'appel direct des fonctions Python de l'exécuteur ne passe pas par cette
vérification d'URL. Ne l'utilise que contre une cible locale, de démonstration
ou explicitement autorisée.

### 4.4 Workflow CI / Pytest

![Workflow de CI et de tests](PROJECT_CI_WORKFLOW.svg)

La configuration de [`.github/workflows/tests.yml`](../.github/workflows/tests.yml)
déclenche un job `test` sur chaque `push` et `pull_request` :

1. checkout du dépôt (`actions/checkout@v4`) ;
2. installation de Python 3.12 (`actions/setup-python@v5`) et cache pip ;
3. installation des dépendances de `requirements.txt` ;
4. exécution de `python -m pytest -q` sur Ubuntu, avec une limite de 15 minutes.

`pytest.ini` fixe `backend/tests` comme répertoire des tests et configure
`addopts = -m "not network"`. Les tests marqués `network` sont donc écartés par
défaut dans la CI. Les deux tests de `test_petstore_api.py` appellent une API
publique et ne sont pas nécessaires pour la vérification locale déterministe.

Les tests Schemathesis de `test_schemathesis.py` utilisent l'application FastAPI
en mémoire via ASGI. `schemathesis.toml` désactive la route d'exécution externe
et certaines vérifications positives sur les endpoints d'upload/LLM.

#### Commandes de développement

Dans PowerShell, depuis la racine :

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pytest -q
```

Exécuter des tests ciblés :

```powershell
python -m pytest backend/tests/test_scenario_generation.py -q
python -m pytest backend/tests/test_api_executor.py backend/tests/test_security.py -q
python -m pytest backend/tests/test_schemathesis.py -q
```

Lister les tests sans les exécuter :

```powershell
python -m pytest --collect-only -q
```

Les tests réseau sont explicitement opt-in :

```powershell
python -m pytest -m network
```

Cette dernière commande contacte le Petstore public. Elle ne doit être lancée
que si l'accès réseau est voulu et autorisé.

### 4.5 Couverture du code Python

L'onglet « Couverture du code » lit `coverage.json` via
`GET /api/code-coverage` et peut ouvrir le rapport HTML servi sous
`/coverage-report/`. La couverture indique les lignes Python exercées par les
tests ; elle ne mesure ni la couverture fonctionnelle de l'API cible ni le taux
de réussite des scénarios générés.

Pour créer ces artefacts localement :

```powershell
python -m pip install pytest-cov
python -m pytest --cov=backend/app --cov-report=json --cov-report=html
```

`pytest-cov` est installé dans l'environnement de travail observé, mais il
n'est pas actuellement déclaré dans `requirements.txt`. Une installation neuve
doit donc ajouter ce paquet séparément pour utiliser cette vue.

## 5. Endpoints HTTP

| Méthode et route | Fonction |
|---|---|
| `GET /` | Sert le tableau de bord `frontend/index.html`. |
| `GET /health` | Vérifie que le backend répond. |
| `GET /docs` | Documentation interactive OpenAPI générée par FastAPI. |
| `POST /api/analyze` | Analyse une spécification envoyée en multipart. |
| `POST /api/generate-tests` | Génère, valide, normalise et sauvegarde des scénarios. |
| `POST /api/execute-tests` | Vérifie l'URL autorisée et exécute les scénarios sauvegardés. |
| `GET /api/latest-execution-report` | Lit le dernier rapport de campagne sauvegardé. |
| `GET /api/code-coverage` | Lit les mesures pytest-cov depuis `coverage.json`. |
| `GET /coverage-report/` | Sert le rapport HTML généré par pytest-cov, s'il existe. |

Le corps de l'endpoint d'exécution accepte notamment :

```json
{
  "base_url": "http://127.0.0.1:8000",
  "allow_destructive": false,
  "path_param_fixtures": {
    "petId": 1
  }
}
```

L'interface actuelle envoie par défaut l'URL de base sans activer les méthodes
destructives. Les options de la requête HTTP restent disponibles pour un client
qui appelle directement l'API.

## 6. Interface, outils et dépendances

### Interface

Le frontend est une page statique en HTML/CSS/JavaScript sans framework
JavaScript. Elle permet d'analyser un fichier, de générer/exécuter les tests,
d'explorer les scénarios et résultats, d'afficher les métriques et d'exporter
les scénarios/rapports en JSON. L'historique est local au navigateur et limité
aux 30 dernières entrées enregistrées.

### Dépendances principales

| Outil | Utilisation |
|---|---|
| Python 3.12 | Runtime utilisé dans la CI. |
| FastAPI + Uvicorn | Backend HTTP et serveur de développement. |
| Pydantic | Validation des corps de requête de l'API. |
| PyYAML + openapi-spec-validator | Lecture YAML et validation OpenAPI. |
| jsonschema | Vérifications de types, formats et contraintes de schémas. |
| requests | Envoi des requêtes vers l'API cible. |
| Groq | Complément optionnel de scénarios à partir d'objectifs détectés. |
| pytest + Schemathesis + Hypothesis | Tests unitaires et de contrat. |
| pytest-cov (optionnel, non épinglé) | Rapport de couverture de code Python. |
| GitHub Actions | Exécution automatique de Pytest sur push et pull request. |

### Variables d'environnement

Copier `.env.example` vers `.env` pour le développement local, puis ajuster les
valeurs nécessaires. Ne jamais versionner de clé réelle.

| Variable | Rôle |
|---|---|
| `GROQ_API_KEY` | Clé nécessaire au complément LLM ; aucun secret n'est requis pour les scénarios Python déterministes. |
| `GROQ_MODEL` | Modèle Groq optionnel ; valeur par défaut `llama-3.3-70b-versatile`. |
| `ALLOWED_BASE_URLS` | Liste séparée par des virgules des cibles admises, comparées exactement. |
| `APP_ENV`, `API_BASE_URL` | Présentes dans l'exemple de configuration ; ne sont pas utilisées par le code applicatif courant. |

## 7. Lire les métriques correctement

| Indicateur | Interprétation |
|---|---|
| Scénarios acceptés / générés | Part des scénarios conservés après validation. Un scénario accepté est cohérent avec les règles codées et le contrat, pas nécessairement correct au regard des règles métier réelles. |
| `PASS` | Le statut HTTP reçu correspond à au moins un statut attendu documenté. |
| `FAIL` | La requête a reçu une réponse, mais son statut n'est pas attendu. Cela peut signaler un défaut de l'API ou un scénario mal adapté. |
| `ERROR` | L'exécution a rencontré une erreur réseau ou technique. |
| `SKIPPED` | Aucun appel n'a été effectué, par exemple pour une méthode d'écriture désactivée ou une fixture absente. |
| Taux de réussite d'exécution | `PASS / (total - SKIPPED)`. Il ne compte pas les scénarios ignorés dans le dénominateur. |
| Couverture du code | Pourcentage de lignes Python parcourues par pytest-cov ; différent de la couverture des endpoints testés. |
| Gain de temps estimé | `scénarios acceptés × minutes manuelles par scénario - durée de génération/validation`. La saisie du temps manuel est une référence utilisateur, pas une mesure automatique. Le calcul n'inclut pas la campagne d'exécution ni la revue/correction des résultats. |

Ainsi, une amélioration du taux `PASS` ne prouve pas seule une amélioration de
la qualité de l'API : il faut aussi surveiller les `FAIL`, `ERROR`, `SKIPPED`,
les statuts attendus et la qualité des données de test.

## 8. Sécurité et limites opérationnelles

- Utiliser uniquement des API locales, de démonstration ou autorisées.
- Garder `allow_destructive` à `false` sauf sur un environnement de test prévu
  pour les écritures/suppressions.
- L'allowlist compare exactement le schéma, l'hôte, le port et le chemin.
- Les redirections ne sont pas suivies afin de limiter les changements de cible.
- Les références OpenAPI externes sont rejetées avant validation/résolution.
- Les réponses d'API et les spécifications peuvent contenir des données
  sensibles : ne pas les publier dans le dépôt ou dans les journaux.
- L'application ne met pas en place d'authentification utilisateur dans le code
  observé ; ne pas exposer le backend directement à un réseau public.
- Une fixture de ressource doit correspondre à un identifiant de test connu ;
  une valeur inventée peut provoquer un `404` ou un échec attendu.

## 9. État de validation observé

Lors de la dernière exécution locale de `python -m pytest -q`, le résultat était
**53 réussis, 2 tests réseau écartés et 1 échec**. L'échec est
`test_generated_scenarios_validate_for_all_example_operations` :
le test attend 75 scénarios, mais le générateur du code présent en produit 63.
La CI sera rouge tant que cette différence entre le test et le comportement
attendu n'est pas résolue. Ce constat est local ; il ne signifie pas qu'un run
GitHub Actions a été effectué.

## 10. Références dans le dépôt

- [README d'installation et d'utilisation](../README.md)
- [Périmètre du projet](PROJECT_SCOPE.md)
- [Configuration Pytest](../pytest.ini)
- [Workflow GitHub Actions](../.github/workflows/tests.yml)
- [Configuration Schemathesis](../schemathesis.toml)
- [Exemple OpenAPI](../examples/README.md)
- [Exemple de configuration locale](../.env.example)
