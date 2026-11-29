
from fastapi import FastAPI, UploadFile, File, HTTPException
import tempfile
from backend.app.generator.scenario_validator import (
    validate_scenarios,
    validate_python_scenarios,
)
from urllib.parse import urlsplit
from urllib.parse import urlparse
from pathlib import Path

from backend.app.parser.openapi_parser import (
    load_specification,
    extract_operations,
)

from backend.app.generator.scenario_generator import (
    generate_scenarios,
    normalize_scenarios,
)


from backend.app.generator.llm_scenario_generator import (
    generate_scenarios_with_llm,
)
# from backend.app.executor.api_executor import execute_scenarios_from_file
from backend.app.executor.api_executor import (
    execute_scenarios_from_file,
    save_scenarios,
)
from pydantic import BaseModel, HttpUrl

app = FastAPI(
    title="Smart API Testing Agent",
    description="Plateforme intelligente de génération et d'exécution de tests API.",
    version="0.1.0",
)


class ExecuteTestsRequest(BaseModel):
    base_url: HttpUrl


@app.get("/health", tags=["Health"])
def health_check() -> dict:
    return {
        "status": "ok",
        "project": "Smart API Testing Agent"
    }


# @app.post(
#     "/api/execute-tests",
#     tags=["Test Execution"],
#     responses={400: {"description": "Requête invalide"}, 404: {"description": "Scénarios introuvables"}},
# )
# def execute_generated_tests(request: ExecuteTestsRequest):
#     try:
#         return execute_scenarios_from_file(str(request.base_url))
#     except FileNotFoundError as error:
#         raise HTTPException(status_code=404, detail=str(error)) from error
#     except ValueError as error:
#         raise HTTPException(status_code=400, detail=str(error)) from error

@app.post(
    "/api/execute-tests",
    tags=["Test Execution"],
    responses={
        400: {"description": "Requête invalide"},
        404: {"description": "Scénarios introuvables"},
    },
)
def execute_generated_tests(request: ExecuteTestsRequest):

    # parsed_url = urlsplit(str(request.base_url))

    # # Autoriser uniquement notre API locale
    # if (
    #     parsed_url.scheme != "http"
    #     or parsed_url.hostname not in {"127.0.0.1", "localhost"}
    #     or parsed_url.port != 8000
    #     or parsed_url.path not in {"", "/"}
    #     or parsed_url.query
    #     or parsed_url.fragment
    # ):
    #     raise HTTPException(
    #         status_code=400,
    #         detail="Seule l'API locale sur le port 8000 est autorisée."
    #     )
    parsed_url = urlparse(str(request.base_url))

    if parsed_url.scheme not in {"http", "https"}:
        raise HTTPException(
        status_code=400,
        detail="Seules les URL HTTP et HTTPS sont autorisées."
    )

    try:
        return execute_scenarios_from_file(str(request.base_url))

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
        
@app.post(
    "/api/analyze",
    tags=["OpenAPI"],
    responses={400: {"description": "Format non pris en charge"}},
)
async def analyze_openapi(file: UploadFile = File(...)):
    filename = file.filename or ""

    if Path(filename).suffix.lower() not in {".json", ".yaml", ".yml"}:
        raise HTTPException(
            status_code=400,
            detail="Format non pris en charge. Utilise JSON ou YAML."
        )

    content = await file.read()

    try:
        with tempfile.NamedTemporaryFile(
            suffix=Path(filename).suffix,
            delete=False
        ) as temp_file:
            temp_file.write(content)
            temp_path = Path(temp_file.name)

        try:
            spec = load_specification(temp_path)
            operations = extract_operations(spec)

            info = spec.get("info", {})

            return {
                "status": "success",
                "api": {
                    "title": info.get("title"),
                    "version": info.get("version"),
                    "openapi_version": spec.get("openapi")
                },
                "total_operations": len(operations),
                "operations": operations
            }

        finally:
            temp_path.unlink(missing_ok=True)

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Erreur lors de l'analyse OpenAPI : {error}"
        )

@app.post(
    "/api/generate-tests",
    tags=["Test Generation"],
    responses={400: {"description": "Format non pris en charge"}},
)
async def generate_api_tests(file: UploadFile = File(...)):
    filename = file.filename or ""

    if Path(filename).suffix.lower() not in {".json", ".yaml", ".yml"}:
        raise HTTPException(
            status_code=400,
            detail="Format non pris en charge. Utilise JSON ou YAML."
        )

    content = await file.read()

    try:
        with tempfile.NamedTemporaryFile(
            suffix=Path(filename).suffix,
            delete=False
        ) as temp_file:
            temp_file.write(content)
            temp_path = Path(temp_file.name)

        try:
            # 1. Charger la spécification OpenAPI
            spec = load_specification(temp_path)

            # 2. Extraire les opérations
            operations = extract_operations(spec)

            # 1. Génération Python
            python_scenarios = generate_scenarios(operations)

            # 2. Génération et validation Python
            accepted_python = []
            rejected_python = []

            for operation in operations:

                operation_python_scenarios = [
                    scenario
                    for scenario in python_scenarios
                    if scenario.get("method") == operation["method"]
                    and scenario.get("path") == operation["path"]
                ]

                accepted, rejected = validate_python_scenarios(
                    operation_python_scenarios,
                    operation,
                )

                accepted_python.extend(accepted)
                rejected_python.extend(rejected)


            # 3. Génération et validation LLM
            accepted_llm = []
            rejected_llm = []

            for operation in operations:

                generated = generate_scenarios_with_llm(operation)

                # Ajouter la méthode et le chemin à chaque scénario
                generated = [
                    {
                        **scenario,
                        "method": operation["method"],
                        "path": operation["path"],
                    }
                    for scenario in generated
                ]

                accepted, rejected = validate_scenarios(
                    generated,
                    operation,
                )

                accepted_llm.extend(accepted)
                rejected_llm.extend(rejected)


            # 4. Fusion des scénarios acceptés
            final_scenarios = normalize_scenarios(
                accepted_python + accepted_llm
            )
            save_scenarios(final_scenarios)
            # 5. Résumé
            return {
                "status": "success",
                "api_title": spec.get("info", {}).get("title", "Unknown API"),
                "total_operations": len(operations),

                "generation_summary": {
                    "python_generated": len(python_scenarios),
                    "python_accepted": len(accepted_python),
                    "python_rejected": len(rejected_python),

                    "llm_generated": len(accepted_llm) + len(rejected_llm),
                    "llm_accepted": len(accepted_llm),
                    "llm_rejected": len(rejected_llm),

                    "total_accepted": len(final_scenarios),
                },

                "scenarios": final_scenarios,

                "validation_details": {
                    "python_rejected": rejected_python,
                    "llm_rejected": rejected_llm,
                },
            }
        finally:
            temp_path.unlink(missing_ok=True)

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Erreur lors de la génération : {error}"
        )
