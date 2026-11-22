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

## 6. Feuille de route

1. Parser OpenAPI et validation de la spécification.
2. Génération de scénarios de tests déterministes.
3. Exécution et validation des réponses HTTP.
4. Intégration du LLM pour proposer des scénarios enrichis.
5. Orchestration du workflow avec LangGraph.
6. Historique, métriques, interface React et CI/CD.

> Important : les tests doivent être exécutés uniquement contre une API locale, de démonstration ou explicitement autorisée. Ne lance pas de tests de charge ou de tests destructifs sur une API de production.
