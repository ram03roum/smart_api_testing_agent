# Smart API Testing Agent

Plateforme de génération et d'exécution de tests API à partir d'une spécification OpenAPI/Swagger.

## Architecture initiale

- `backend/app/parser/` : chargement et analyse des spécifications OpenAPI.
- `backend/app/generator/` : génération des scénarios de tests (à développer).
- `backend/app/executor/` : exécution des tests HTTP (à développer).
- `backend/app/analyzer/` : analyse des résultats et métriques (à développer).
- `backend/app/agent/` : orchestration LangGraph (à développer).
- `backend/tests/` : tests unitaires du projet.
- `examples/` : spécifications OpenAPI utilisées pour les essais.
- `docs/` : documentation et décisions techniques.

## 1. Pré-requis

- Python 3.12 recommandé
- Git
- VS Code (ou un autre éditeur)

## 2. Installation sous Windows PowerShell

À la racine du projet :

```powershell
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Si PowerShell bloque l'activation, tu peux lancer cette commande dans le terminal courant :

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

## 3. Ajouter ton fichier Swagger

Copie le fichier que tu as téléchargé dans `examples/` et nomme-le `swagger.json`.

Le fichier doit être une spécification OpenAPI au format JSON ou YAML.

## 4. Vérifier la spécification

Depuis la racine du projet, avec l'environnement virtuel activé :

```powershell
python -m backend.app.parser.openapi_parser examples/swagger.json
```

Le programme affiche le titre, la version et la liste des opérations détectées.

## 5. Lancer l'API backend

```powershell
uvicorn backend.app.main:app --reload
```

Puis ouvre `http://127.0.0.1:8000/docs`.

`POST /api/execute-tests` n'appelle que les URL listées dans `ALLOWED_BASE_URLS`
(voir `.env.example`). Les méthodes POST, PUT, PATCH et DELETE sont ignorées sauf
si la requête contient `"allow_destructive": true`.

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

## 6. Schemathesis

[Schemathesis](https://schemathesis.readthedocs.io/) génère des requêtes à partir du contrat OpenAPI et vérifie les réponses (pas d'erreur 5xx, code et contenu conformes au schéma).

La configuration est dans `schemathesis.toml` et les tests sont dans `backend/tests/test_schemathesis.py`. Cette intégration :

- charge l'application FastAPI directement en mémoire via ASGI;
- désactive `POST /api/execute-tests` pour éviter les requêtes externes;
- désactive les vérifications de positivité sur les routes qui utilisent un fichier uploadé ou le LLM;
- impose un timeout de requête de 10 secondes.

Depuis la racine, avec l'environnement virtuel activé :

```powershell
pytest backend/tests/test_schemathesis.py
```

Pour viser l'API déjà démarrée sur `http://127.0.0.1:8000` :

```powershell
schemathesis run http://127.0.0.1:8000/openapi.json --config-file schemathesis.toml
```

Pour une autre API autorisée, passe le schéma et l'URL de base :

```powershell
schemathesis run examples/swagger.json --url https://petstore3.swagger.io/api/v3
```

Avant tout push, exécute au minimum :

```powershell
python -m pytest -q
```

Les tests qui appellent une API externe sont ignorés par défaut. Pour les lancer :

```powershell
python -m pytest -m network
```

Ne lance ces commandes que sur une API locale, de démonstration ou explicitement autorisée. Ne lance pas Schemathesis contre la production, sans données de test dédiées ni autorisation explicite.

## 7. Feuille de route

1. Parser OpenAPI et validation de la spécification.
2. Génération de scénarios de tests déterministes.
3. Exécution et validation des réponses HTTP.
4. Intégration du LLM pour proposer des scénarios enrichis.
5. Orchestration du workflow avec LangGraph.
6. Historique, métriques, interface React et CI/CD.

> Important : les tests doivent être exécutés uniquement contre une API locale, de démonstration ou explicitement autorisée. Ne lance pas de tests de charge ou de tests destructifs sur une API de production.
