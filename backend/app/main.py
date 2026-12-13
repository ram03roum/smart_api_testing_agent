
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
import asyncio
import json
import re
import time
import tempfile
from typing import Any
from fastapi.staticfiles import StaticFiles
from backend.app.generator.scenario_validator import (
    validate_scenarios,
    validate_python_scenarios,
)
from pathlib import Path

from backend.app.security import is_allowed_base_url

from backend.app.parser.openapi_parser import (
    load_specification,
    extract_operations,
)

from backend.app.generator.scenario_generator import (
    generate_scenarios,
    normalize_scenarios,
    expected_status_candidates_for_scenario,
    llm_test_objectives,
    path_parameters_requiring_fixture,
)


from backend.app.generator.llm_scenario_generator import (
    generate_scenarios_with_llm,
)
# from backend.app.executor.api_executor import execute_scenarios_from_file
from backend.app.executor.api_executor import (
    execute_scenarios_from_file,
    save_scenarios,
)
from pydantic import BaseModel, Field, HttpUrl, StrictBool

app = FastAPI(
    title="Smart API Testing Agent",
    description="Plateforme intelligente de génération et d'exécution de tests API.",
    version="0.1.0",
)

INTERFACE_FILE = Path(__file__).resolve().parents[2] / "frontend" / "index.html"
LATEST_EXECUTION_FILE = (
    Path(__file__).resolve().parents[2]
    / "generated"
    / "latest-execution-report.json"
)


@app.get("/", include_in_schema=False)
def app_interface():
    """Serve the project dashboard; API documentation remains at /docs."""

    if not INTERFACE_FILE.is_file():
        raise HTTPException(status_code=404, detail="Interface HTML introuvable.")
    return FileResponse(INTERFACE_FILE, media_type="text/html")


def _retry_after_seconds(error: Exception) -> float | None:
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {}) or {}
    raw_delay = headers.get("retry-after") or headers.get("Retry-After")
    if raw_delay is not None:
        try:
            return max(0.0, float(raw_delay))
        except (TypeError, ValueError):
            pass
    match = re.search(r"try again in\s+([0-9]+(?:\.[0-9]+)?)\s*s", str(error), re.I)
    return float(match.group(1)) if match else None


async def _generate_scenarios_with_retry(
    operation: dict,
    coverage_plan: list[dict[str, str]],
    python_scenarios: list[dict],
    repair_feedback: list[dict[str, Any]] | None = None,
) -> list[dict]:
    try:
        return generate_scenarios_with_llm(
            operation,
            coverage_plan=coverage_plan,
            python_scenarios=python_scenarios,
            repair_feedback=repair_feedback,
        )
    except Exception as error:
        if getattr(error, "status_code", None) != 429:
            raise
        delay = _retry_after_seconds(error)
        if delay is None or delay > 15:
            raise
        await asyncio.sleep(delay + 0.25)
        return generate_scenarios_with_llm(
            operation,
            coverage_plan=coverage_plan,
            python_scenarios=python_scenarios,
            repair_feedback=repair_feedback,
        )


def _prepare_llm_scenarios(
    scenarios: list[dict[str, Any]], operation: dict[str, Any]
) -> list[dict[str, Any]]:
    """Attach contract-derived operation data and statuses to LLM output."""

    prepared_scenarios = []
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            prepared_scenarios.append(scenario)
            continue
        scenario_type = scenario.get("type")
        violations = scenario.get("expected_violations")
        if isinstance(violations, list) and violations:
            scenario_type = "negative"
        elif scenario_type not in {"positive", "negative"}:
            scenario_type = "positive"

        prepared = {
            **scenario,
            "method": operation["method"],
            "path": operation["path"],
            "type": scenario_type,
            "expected_status_candidates": expected_status_candidates_for_scenario(
                {**scenario, "type": scenario_type}, operation
            ),
        }
        prepared.pop("requires_fixture", None)
        if scenario_type == "positive":
            required_fixtures = path_parameters_requiring_fixture(
                operation, prepared.get("path_params")
            )
            if required_fixtures:
                prepared["requires_fixture"] = required_fixtures
        prepared_scenarios.append(prepared)
    return prepared_scenarios


class ExecuteTestsRequest(BaseModel):
    base_url: HttpUrl
    # POST, PUT, PATCH et DELETE ne partent que sur demande explicite.
    allow_destructive: StrictBool = False
    # Valeurs de ressources connues, indexées par nom de paramètre de chemin.
    path_param_fixtures: dict[str, Any] = Field(default_factory=dict)


@app.get("/health", tags=["Health"])
def health_check() -> dict:
    return {
        "status": "ok",
        "project": "Smart API Testing Agent"
    }


@app.post(
    "/api/execute-tests",
    tags=["Test Execution"],
    responses={
        400: {"description": "Requête invalide"},
        403: {"description": "URL non autorisée"},
        404: {"description": "Scénarios introuvables"},
    },
)
def execute_generated_tests(request: ExecuteTestsRequest):
    base_url = str(request.base_url)

    try:
        if not is_allowed_base_url(base_url):
            raise HTTPException(
                status_code=403,
                detail=(
                    "URL non autorisée. Ajoute-la à ALLOWED_BASE_URLS "
                    "dans le fichier .env."
                ),
            )
        report = execute_scenarios_from_file(
            base_url,
            allow_destructive=request.allow_destructive,
            path_param_fixtures=request.path_param_fixtures,
        )
        LATEST_EXECUTION_FILE.parent.mkdir(parents=True, exist_ok=True)
        LATEST_EXECUTION_FILE.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return report

    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
PROJECT_ROOT = Path(__file__).resolve().parents[2]
COVERAGE_JSON = PROJECT_ROOT / "coverage.json"

# Rapport HTML complet de pytest-cov, consultable à /coverage-report/
app.mount(
    "/coverage-report",
    StaticFiles(directory=PROJECT_ROOT / "htmlcov", html=True, check_dir=False),
    name="coverage-report",
)


@app.get(
    "/api/code-coverage",
    tags=["Coverage"],
    responses={404: {"description": "coverage.json absent : lancer pytest avec --cov-report=json"}},
)
def code_coverage():
    if not COVERAGE_JSON.is_file():
        raise HTTPException(
            status_code=404,
            detail="coverage.json introuvable. Lancez : python -m pytest --cov --cov-report=json --cov-report=html",
        )
    data = json.loads(COVERAGE_JSON.read_text(encoding="utf-8"))
    files = [
        {
            "file": name.replace("\\", "/"),
            "statements": f["summary"]["num_statements"],
            "missing": f["summary"]["missing_lines"],
            "percent": round(f["summary"]["percent_covered"], 1),
        }
        for name, f in data.get("files", {}).items()
    ]
    totals = data.get("totals", {})
    return {
        "generated_at": data.get("meta", {}).get("timestamp"),
        "total_percent": round(totals.get("percent_covered", 0), 1),
        "files": sorted(files, key=lambda x: x["file"]),
    }

@app.get(
    "/api/latest-execution-report",
    tags=["Test Execution"],
    responses={
        404: {"description": "Aucun rapport disponible"},
        500: {"description": "Rapport d'exécution invalide"},
    },
)
def get_latest_execution_report():
    if not LATEST_EXECUTION_FILE.is_file():
        raise HTTPException(status_code=404, detail="Aucun rapport disponible.")
    try:
        return json.loads(LATEST_EXECUTION_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=500, detail="Le dernier rapport d'exécution est invalide."
        ) from error
        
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
    generation_started = time.perf_counter()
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
            python_generation_started = time.perf_counter()
            python_scenarios = generate_scenarios(operations)
            python_generation_ms = (time.perf_counter() - python_generation_started) * 1000

            # 2. Génération et validation Python
            accepted_python = []
            rejected_python = []
            python_validation_started = time.perf_counter()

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

            python_validation_ms = (time.perf_counter() - python_validation_started) * 1000

            # 3. Génération et validation LLM
            llm_phase_started = time.perf_counter()
            accepted_llm = []
            rejected_llm = []
            llm_errors = []
            llm_skipped_details = []
            llm_operations_processed = 0
            llm_scenarios_generated = 0
            llm_objectives_requested = 0
            llm_repaired_accepted = 0
            llm_initial_rejected = 0
            llm_repair_generated = 0
            llm_repair_attempts = 0

            for operation in operations:
                operation_python_scenarios = [
                    scenario for scenario in accepted_python
                    if scenario.get("method") == operation["method"]
                    and scenario.get("path") == operation["path"]
                ]
                coverage_plan = llm_test_objectives(
                    operation, operation_python_scenarios
                )
                if not coverage_plan:
                    llm_skipped_details.append({
                        "method": operation["method"],
                        "path": operation["path"],
                        "reason_code": "NO_UNCOVERED_OBJECTIVES",
                        "reason": (
                            "Les cas déterministes couvrent déjà les objectifs "
                            "contractuels identifiés pour cette opération."
                        ),
                    })
                    continue

                llm_objectives_requested += len(coverage_plan)
                try:
                    llm_operations_processed += 1
                    generated = await _generate_scenarios_with_retry(
                        operation,
                        coverage_plan,
                        operation_python_scenarios,
                    )
                except Exception as error:
                    status_code = getattr(error, "status_code", None)
                    error_text = str(error).lower()
                    if status_code == 429:
                        error_category = "RATE_LIMITED"
                        message = (
                            "Groq a atteint sa limite de tokens (HTTP 429); "
                            "les scénarios Python ont été conservés."
                        )
                    elif "tronquée" in error_text:
                        error_category = "TRUNCATED_RESPONSE"
                        message = "La réponse Groq était tronquée; les scénarios Python ont été conservés."
                    elif "json invalide" in error_text or "scenarios doit être" in error_text:
                        error_category = "INVALID_RESPONSE"
                        message = "La réponse Groq n'était pas un JSON de scénarios valide."
                    elif "groq_api_key" in error_text:
                        error_category = "CONFIGURATION"
                        message = "La clé GROQ_API_KEY est absente; les scénarios Python ont été conservés."
                    else:
                        error_category = "UNAVAILABLE"
                        message = "Groq n'a pas pu générer de scénarios; les scénarios Python ont été conservés."
                    llm_errors.append({
                        "method": operation["method"],
                        "path": operation["path"],
                        "category": error_category,
                        "message": message,
                    })
                    continue

                llm_scenarios_generated += len(generated)
                generated = _prepare_llm_scenarios(generated, operation)
                accepted, rejected = validate_scenarios(generated, operation)
                llm_initial_rejected += len(rejected)

                if rejected:
                    llm_repair_attempts += 1
                    repair_feedback = [
                        {
                            "scenario": item.get("scenario"),
                            "errors": item.get("reason", []),
                        }
                        for item in rejected[:10]
                    ]
                    try:
                        repaired = await _generate_scenarios_with_retry(
                            operation,
                            coverage_plan,
                            operation_python_scenarios + accepted,
                            repair_feedback=repair_feedback,
                        )
                        llm_scenarios_generated += len(repaired)
                        llm_repair_generated += len(repaired)
                        repaired = _prepare_llm_scenarios(repaired, operation)
                        accepted_repaired, rejected = validate_scenarios(
                            repaired, operation
                        )
                        accepted.extend(accepted_repaired)
                        llm_repaired_accepted += len(accepted_repaired)
                    except Exception as error:
                        llm_errors.append({
                            "method": operation["method"],
                            "path": operation["path"],
                            "category": "VALIDATION_REPAIR_UNAVAILABLE",
                            "message": (
                                "La correction LLM après validation a échoué; "
                                "les scénarios initiaux valides sont conservés."
                            ),
                            "detail": str(error),
                        })

                accepted_llm.extend(accepted)
                rejected_llm.extend(rejected)

            llm_phase_ms = (time.perf_counter() - llm_phase_started) * 1000

            # 4. Fusion des scénarios acceptés
            final_scenarios = normalize_scenarios(
                accepted_python + accepted_llm
            )
            accepted_before_deduplication = len(accepted_python) + len(accepted_llm)
            save_scenarios(final_scenarios)
            # 5. Résumé
            return {
                "status": "success",
                "api_title": spec.get("info", {}).get("title", "Unknown API"),
                "total_operations": len(operations),

                "generation_summary": {
                    "python_generated": len(python_scenarios),
                    "python_operations_processed": len(operations),
                    "python_generation_ms": round(python_generation_ms, 2),
                    "python_validation_ms": round(python_validation_ms, 2),
                    "python_accepted": len(accepted_python),
                    "python_rejected": len(rejected_python),

                    "llm_generated": llm_scenarios_generated,
                    "llm_repair_generated": llm_repair_generated,
                    "llm_repair_attempts": llm_repair_attempts,
                    "llm_accepted": len(accepted_llm),
                    "llm_repaired_accepted": llm_repaired_accepted,
                    "llm_initial_rejected": llm_initial_rejected,
                    "llm_rejected": len(rejected_llm),
                    "llm_operations_processed": llm_operations_processed,
                    "llm_objectives_requested": llm_objectives_requested,
                    "llm_skipped": len(llm_skipped_details),
                    "llm_skipped_simple_operations": len(llm_skipped_details),
                    "llm_errors": len(llm_errors),
                    "llm_phase_ms": round(llm_phase_ms, 2),
                    "total_generation_ms": round(
                        (time.perf_counter() - generation_started) * 1000, 2
                    ),
                    "llm_acceptance_rate": (
                        round(len(accepted_llm) / llm_scenarios_generated, 4)
                        if llm_scenarios_generated else 0.0
                    ),
                    "llm_initial_rejection_rate": (
                        round(
                            llm_initial_rejected
                            / (llm_scenarios_generated - llm_repair_generated),
                            4,
                        )
                        if llm_scenarios_generated > llm_repair_generated
                        else 0.0
                    ),
                    "llm_final_rejection_rate": (
                        round(len(rejected_llm) / llm_scenarios_generated, 4)
                        if llm_scenarios_generated else 0.0
                    ),
                    "python_rejection_rate": (
                        round(len(rejected_python) / len(python_scenarios), 4)
                        if python_scenarios else 0.0
                    ),
                    "distinct_llm_test_objectives": len({
                        json.dumps({
                            "type": scenario.get("type"),
                            "scenario": scenario.get("scenario"),
                            "parameter": scenario.get("parameter"),
                            "expected_violations": sorted(
                                scenario.get("expected_violations", []),
                                key=lambda item: json.dumps(item, sort_keys=True),
                            ),
                        }, sort_keys=True, ensure_ascii=False)
                        for scenario in accepted_llm
                    }),

                    "total_accepted": len(final_scenarios),
                    "duplicates_removed": (
                        accepted_before_deduplication - len(final_scenarios)
                    ),
                },

                "scenarios": final_scenarios,

                "validation_details": {
                    "python_rejected": rejected_python,
                    "llm_rejected": rejected_llm,
                    "llm_errors": llm_errors,
                    "llm_skipped": llm_skipped_details,
                },
            }
        finally:
            temp_path.unlink(missing_ok=True)

    except Exception as error:
        raise HTTPException(
            status_code=400,
            detail=f"Erreur lors de la génération : {error}"
        )
