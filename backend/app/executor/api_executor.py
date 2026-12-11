
# import json
# import re
# import time
# from pathlib import Path
# from typing import Any
# from urllib.parse import quote

# import requests

# from backend.app.config import EXAMPLES_DIR


# DEFAULT_SCENARIOS_FILE = EXAMPLES_DIR / "response_test_schemathesis.json"


# def execute_request(
#     base_url: str,
#     method: str,
#     path: str,
#     path_params: dict[str, Any] | None = None,
#     params: dict[str, Any] | None = None,
#     headers: dict[str, str] | None = None,
#     json_body: Any = None,
#     timeout: int = 15,
# ) -> dict[str, Any]:
#     """
#     Exécute une requête HTTP à partir des paramètres d'un scénario.
#     """

#     # Remplacer les paramètres du chemin
#     path_params = path_params or {}

#     for name, value in path_params.items():
#         placeholder = "{" + name + "}"
#         encoded_value = quote(str(value), safe="")
#         path = path.replace(placeholder, encoded_value)

#     url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"

#     start_time = time.perf_counter()

#     try:
#         response = requests.request(
#             method=method.upper(),
#             url=url,
#             params=params,
#             headers=headers,
#             json=json_body,
#             timeout=timeout,
#         )

#         elapsed_time = (time.perf_counter() - start_time) * 1000

#         try:
#             response_body = response.json()
#         except ValueError:
#             response_body = response.text

#         return {
#             "url": response.url,
#             "method": method.upper(),
#             "status_code": response.status_code,
#             "success": 200 <= response.status_code < 300,
#             "response_time_ms": round(elapsed_time, 2),
#             "content_type": response.headers.get("Content-Type"),
#             "body": response_body,
#         }

#     except requests.RequestException as error:
#         return {
#             "url": url,
#             "method": method.upper(),
#             "success": False,
#             "error": str(error),
#         }


# def load_scenarios(
#     file_path: str | Path = DEFAULT_SCENARIOS_FILE,
# ) -> list[dict[str, Any]]:
#     path = Path(file_path)
#     if not path.is_file():
#         raise FileNotFoundError(f"Fichier de scénarios introuvable : {path}")

#     data = json.loads(path.read_text(encoding="utf-8"))
#     if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list):
#         raise ValueError("Le fichier doit contenir une liste « scenarios ».")

#     scenarios = data["scenarios"]
#     if any(not isinstance(scenario, dict) for scenario in scenarios):
#         raise ValueError("Chaque élément de « scenarios » doit être un objet.")
#     return scenarios


# def execute_scenarios(
#     base_url: str,
#     scenarios: list[dict[str, Any]],
#     timeout: int = 15,
#     progress_callback=None,
# ) -> dict[str, Any]:
#     results = []

#     for index, scenario in enumerate(scenarios, start=1):
#         method = scenario.get("method")
#         path = scenario.get("path")
#         result = {
#             "id": scenario.get("id"),
#             "scenario": scenario.get("scenario"),
#             "description": scenario.get("description"),
#             "method": method,
#             "path": path,
#             "expected_statuses": [],
#             "actual_status": None,
#             "response_time_ms": None,
#             "url": None,
#             "content_type": None,
#             "response_body": None,
#             "execution": None,
#             "error": None,
#             "reason": None,
#         }

#         expected_statuses = scenario.get("expected_status_candidates")
#         if expected_statuses is None:
#             expected_status = scenario.get("expected_status")
#             expected_statuses = [] if expected_status is None else [expected_status]

#         if not isinstance(expected_statuses, list):
#             result.update(
#                 status="ERROR",
#                 error="Les statuts HTTP attendus doivent être une liste.",
#             )
#             results.append(result)
#             if progress_callback is not None:
#                 progress_callback(index, len(scenarios), result)
#             continue

#         try:
#             result["expected_statuses"] = [
#                 int(status) for status in expected_statuses
#             ]
#         except (TypeError, ValueError):
#             result.update(
#                 status="ERROR",
#                 error=f"Codes HTTP attendus invalides dans le scénario {index}.",
#             )
#             results.append(result)
#             if progress_callback is not None:
#                 progress_callback(index, len(scenarios), result)
#             continue

#         if not isinstance(method, str) or not method or not isinstance(path, str) or not path:
#             result.update(
#                 status="SKIPPED",
#                 reason="Le scénario ne contient pas les champs method et path.",
#             )
#             results.append(result)
#             if progress_callback is not None:
#                 progress_callback(index, len(scenarios), result)
#             continue

#         path_params = scenario.get("path_params") or {}
#         if not isinstance(path_params, dict):
#             result.update(
#                 status="ERROR",
#                 error="path_params doit être un objet.",
#             )
#             results.append(result)
#             if progress_callback is not None:
#                 progress_callback(index, len(scenarios), result)
#             continue

#         missing_path_params = [
#             name
#             for name in re.findall(r"\{([^{}]+)\}", path)
#             if name not in path_params
#         ]
#         if missing_path_params:
#             result.update(
#                 status="SKIPPED",
#                 reason=(
#                     "Paramètre(s) de chemin sans valeur : "
#                     + ", ".join(missing_path_params)
#                 ),
#             )
#             results.append(result)
#             if progress_callback is not None:
#                 progress_callback(index, len(scenarios), result)
#             continue

#         execution = execute_request(
#             base_url=base_url,
#             method=method,
#             path=path,
#             path_params=path_params,
#             params=scenario.get("query_params"),
#             headers=scenario.get("headers"),
#             json_body=scenario.get("json_body"),
#             timeout=timeout,
#         )
#         result["execution"] = execution
#         result.update(
#             url=execution.get("url"),
#             actual_status=execution.get("status_code"),
#             response_time_ms=execution.get("response_time_ms"),
#             content_type=execution.get("content_type"),
#             response_body=execution.get("body"),
#         )

#         if "error" in execution:
#             result.update(status="ERROR", error=execution["error"])
#         elif not result["expected_statuses"]:
#             result.update(
#                 status="ERROR",
#                 error="Aucun statut HTTP attendu n'est défini pour ce scénario.",
#             )
#         elif execution["status_code"] in result["expected_statuses"]:
#             result["status"] = "PASS"
#         else:
#             result.update(
#                 status="FAIL",
#                 reason=(
#                     f"Statut HTTP {execution['status_code']} reçu; "
#                     f"attendu : {result['expected_statuses']}."
#                 ),
#             )

#         results.append(result)
#         if progress_callback is not None:
#             progress_callback(index, len(scenarios), result)
#         if (
#         method.upper() == "POST"
#         and path.split("?")[0].rstrip("/") == "/api/execute-tests"
#         ):
#             result.update(
#             status="SKIPPED",
#             reason="L'exécution récursive de /api/execute-tests est interdite.",
#             )
#             results.append(result)

#         if progress_callback is not None:
#             progress_callback(index, len(scenarios), result)

#         continue
#     summary = {
#         status: sum(result["status"] == status for result in results)
#         for status in ("PASS", "FAIL", "ERROR", "SKIPPED")
#     }
#     return {
#         "total": len(results),
#         "summary": summary,
#         "passed": summary["PASS"],
#         "failed": summary["FAIL"],
#         "errors": summary["ERROR"],
#         "skipped": summary["SKIPPED"],
#         "results": results,
#     }


# def execute_scenarios_from_file(
#     base_url: str,
#     file_path: str | Path = DEFAULT_SCENARIOS_FILE,
#     timeout: int = 15,
# ) -> dict[str, Any]:
#     return execute_scenarios(
#         base_url=base_url,
#         scenarios=load_scenarios(file_path),
#         timeout=timeout,
#     )
import json
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests

from backend.app.config import PROJECT_ROOT


# Fichier contenant les derniers scénarios générés et validés
GENERATED_DIR = PROJECT_ROOT / "generated"
DEFAULT_SCENARIOS_FILE = GENERATED_DIR / "scenarios.json"

# Méthodes qui ne modifient pas les données de l'API testée
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _resource_prefix(path: str) -> str:
    """Return the collection path shared by a list and detail endpoint."""

    path = path.split("?", 1)[0].rstrip("/")
    placeholder = re.search(r"/\{[^{}]+\}", path)
    if placeholder:
        return path[:placeholder.start()].rstrip("/") or "/"
    parent, _, leaf = path.rpartition("/")
    if leaf.casefold().startswith("findby"):
        return parent or "/"
    return path or "/"


def _response_values_for_parameter(body: Any, parameter_name: str) -> list[Any]:
    """Find real scalar values in a prior successful response for a fixture."""

    name = parameter_name.casefold()
    suffix_match = re.search(r"[A-Z]([^A-Z]+)$", parameter_name)
    suffix = (
        "id" if name.endswith("id")
        else suffix_match.group(1).casefold() if suffix_match
        else name
    )
    aliases = {name, suffix}
    found: list[Any] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if str(key).casefold() in aliases:
                    if isinstance(child, list):
                        for item in child:
                            if isinstance(item, (str, int, float)) and not isinstance(item, bool):
                                found.append(item)
                            elif isinstance(item, dict):
                                for preferred in ("name", "id"):
                                    candidate = item.get(preferred)
                                    if isinstance(candidate, (str, int, float)) and not isinstance(candidate, bool):
                                        found.append(candidate)
                                        break
                    elif isinstance(child, (str, int, float)) and not isinstance(child, bool):
                        found.append(child)
                visit(child)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(body)
    return list(dict.fromkeys(found))


def save_scenarios(
    scenarios: list[dict[str, Any]],
    file_path: str | Path = DEFAULT_SCENARIOS_FILE,
) -> Path:
    """Enregistre les scénarios acceptés pour leur exécution ultérieure."""

    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    data = {
        "total": len(scenarios),
        "scenarios": scenarios,
    }

    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    return path


def execute_request(
    base_url: str,
    method: str,
    path: str,
    path_params: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    json_body: Any = None,
    timeout: int = 15,
    session: requests.Session | None = None,
) -> dict[str, Any]:
    """Exécute une requête HTTP à partir d'un scénario."""

    path_params = path_params or {}

    for name, value in path_params.items():
        placeholder = "{" + name + "}"
        encoded_value = quote(str(value), safe="")
        path = path.replace(placeholder, encoded_value)

    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    start_time = time.perf_counter()

    try:
        requester = session if session is not None else requests
        response = requester.request(
            method=method.upper(),
            url=url,
            params=params,
            headers=headers,
            json=json_body,
            timeout=timeout,
            # Une redirection pourrait mener hors des URL autorisées.
            allow_redirects=False,
        )

        elapsed_time = (time.perf_counter() - start_time) * 1000

        try:
            response_body = response.json()
        except ValueError:
            response_body = response.text

        return {
            "url": response.url,
            "method": method.upper(),
            "status_code": response.status_code,
            "success": 200 <= response.status_code < 300,
            "response_time_ms": round(elapsed_time, 2),
            "content_type": response.headers.get("Content-Type"),
            "body": response_body,
        }

    except requests.RequestException as error:
        return {
            "url": url,
            "method": method.upper(),
            "success": False,
            "error": str(error),
        }


def load_scenarios(
    file_path: str | Path = DEFAULT_SCENARIOS_FILE,
) -> list[dict[str, Any]]:
    """Charge les scénarios enregistrés."""

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Aucun scénario généré trouvé : {path}. "
            "Exécute d'abord /api/generate-tests."
        )

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(
            f"Le fichier de scénarios contient un JSON invalide : {error}"
        ) from error

    if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list):
        raise ValueError(
            "Le fichier doit contenir une liste appelée 'scenarios'."
        )

    scenarios = data["scenarios"]

    if any(not isinstance(scenario, dict) for scenario in scenarios):
        raise ValueError(
            "Chaque scénario doit être représenté par un objet JSON."
        )

    return scenarios


def _execute_scenarios(
    base_url: str,
    scenarios: list[dict[str, Any]],
    timeout: int = 15,
    progress_callback=None,
    session: requests.Session | None = None,
    allow_destructive: bool = False,
    path_param_fixtures: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Exécute une liste de scénarios et classe les résultats."""

    execution_started = time.perf_counter()
    results = []
    path_param_fixtures = path_param_fixtures or {}
    discovered_path_fixtures: dict[tuple[str, str], Any] = {}
    discovered_query_fixtures: dict[tuple[str, str], list[Any]] = {}

    for index, scenario in enumerate(scenarios, start=1):
        method = scenario.get("method")
        path = scenario.get("path")

        result = {
            "id": scenario.get("id"),
            "scenario": scenario.get("scenario"),
            "description": scenario.get("description"),
            "method": method,
            "path": path,
            "expected_statuses": [],
            "actual_status": None,
            "response_time_ms": None,
            "url": None,
            "content_type": None,
            "response_body": None,
            "execution": None,
            "status": None,
            "error": None,
            "reason": None,
            "fixtures_used": {},
            "query_fixtures_used": {},
        }

        expected_statuses = scenario.get("expected_status_candidates")

        if expected_statuses is None:
            expected_statuses = scenario.get("expected_statuses")

        if expected_statuses is None:
            expected_status = scenario.get("expected_status")
            expected_statuses = [] if expected_status is None else [expected_status]

        if isinstance(expected_statuses, (int, str)):
            expected_statuses = [expected_statuses]

        if not isinstance(expected_statuses, list):
            result.update(
                status="ERROR",
                error="Les statuts HTTP attendus doivent être une liste.",
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        try:
            result["expected_statuses"] = [
                int(status) for status in expected_statuses
            ]
        except (TypeError, ValueError):
            result.update(
                status="ERROR",
                error=f"Codes HTTP attendus invalides dans le scénario {index}.",
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        if (
            not isinstance(method, str)
            or not method
            or not isinstance(path, str)
            or not path
        ):
            result.update(
                status="SKIPPED",
                reason="Le scénario ne contient pas les champs method et path.",
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        # An unjudgeable scenario must not send a request and only then become
        # ERROR. Check this after route completeness so malformed entries keep
        # their more useful missing-method/path reason.
        if not result["expected_statuses"]:
            result.update(
                status="SKIPPED",
                reason=(
                    "Scénario ignoré avant l'appel : aucun statut HTTP attendu "
                    "n'est défini. Regénère ou corrige ce scénario."
                ),
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        required_fixtures = scenario.get("requires_fixture")
        if isinstance(required_fixtures, str):
            required_fixtures = [required_fixtures]
        resource_prefix = _resource_prefix(path)
        available_fixtures = {
            name: path_param_fixtures[name]
            if name in path_param_fixtures
            else discovered_path_fixtures[(resource_prefix, name)]
            for name in (required_fixtures or [])
            if name in path_param_fixtures
            or (resource_prefix, name) in discovered_path_fixtures
        }
        unresolved_fixtures = [
            name for name in (required_fixtures or [])
            if name not in available_fixtures
        ]
        if unresolved_fixtures:
            fixture_names = (
                ", ".join(str(name) for name in unresolved_fixtures)
            )
            result.update(
                status="SKIPPED",
                reason=(
                    "Données de test manquantes pour les paramètres de chemin : "
                    f"{fixture_names}. Fournis une fixture connue pour exécuter ce cas."
                ),
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        skip_reason = None
        if (
            method.upper() == "POST"
            and path.split("?")[0].rstrip("/").endswith("/api/execute-tests")
        ):
            skip_reason = "L'exécution récursive de /api/execute-tests est interdite."
        elif not allow_destructive and method.upper() not in SAFE_METHODS:
            skip_reason = (
                f"Méthode {method.upper()} non exécutée : "
                "envoie allow_destructive=true pour l'autoriser."
            )

        if skip_reason:
            result.update(status="SKIPPED", reason=skip_reason)
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        path_params = scenario.get("path_params") or {}
        raw_query_params = scenario.get("query_params") or {}
        query_params = (
            dict(raw_query_params)
            if isinstance(raw_query_params, dict)
            else raw_query_params
        )
        headers = scenario.get("headers") or {}

        if not isinstance(path_params, dict):
            result.update(
                status="ERROR",
                error="path_params doit être un objet.",
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        path_params = dict(path_params)
        path_placeholders = set(re.findall(r"\{([^{}]+)\}", path))
        # A supplied fixture replaces generated placeholders only for cases
        # explicitly marked as needing a real resource. Keep invalid-type and
        # non-existing cases intact so a fixture cannot turn them into a
        # successful lookup and produce a misleading FAIL.
        fixture_names = set(required_fixtures or [])
        path_params.update({
            name: value for name, value in available_fixtures.items()
            if name in path_placeholders and name in fixture_names
        })
        result["fixtures_used"] = {
            name: value for name, value in available_fixtures.items()
            if name in path_placeholders
        }

        if not isinstance(query_params, dict):
            result.update(
                status="ERROR",
                error="query_params doit être un objet.",
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        if method.upper() in SAFE_METHODS and scenario.get("type") != "negative":
            for name, value in query_params.items():
                key = (resource_prefix, str(name))
                discovered_values = discovered_query_fixtures.get(key)
                if isinstance(value, list) and discovered_values:
                    replacement = discovered_values[:max(1, len(value))]
                    query_params[name] = replacement
                    result["query_fixtures_used"][name] = replacement

        if not isinstance(headers, dict):
            result.update(
                status="ERROR",
                error="headers doit être un objet.",
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        missing_path_params = [
            name
            for name in re.findall(r"\{([^{}]+)\}", path)
            if name not in path_params
        ]

        if missing_path_params:
            result.update(
                status="SKIPPED",
                reason=(
                    "Paramètre(s) de chemin sans valeur : "
                    + ", ".join(missing_path_params)
                ),
            )
            results.append(result)

            if progress_callback is not None:
                progress_callback(index, len(scenarios), result)

            continue

        execution = execute_request(
            base_url=base_url,
            method=method,
            path=path,
            path_params=path_params,
            params=query_params,
            headers=headers,
            json_body=scenario.get("json_body"),
            timeout=timeout,
            session=session,
        )

        result["execution"] = execution
        result.update(
            url=execution.get("url"),
            actual_status=execution.get("status_code"),
            response_time_ms=execution.get("response_time_ms"),
            content_type=execution.get("content_type"),
            response_body=execution.get("body"),
        )

        if "error" in execution:
            result.update(
                status="ERROR",
                error=execution["error"],
            )

        elif execution["status_code"] in result["expected_statuses"]:
            result["status"] = "PASS"

        else:
            result.update(
                status="FAIL",
                reason=(
                    f"Statut HTTP {execution['status_code']} reçu ; "
                    f"statut(s) attendu(s) : {result['expected_statuses']}."
                ),
            )

        results.append(result)

        if (
            method.upper() in SAFE_METHODS
            and isinstance(result.get("actual_status"), int)
            and 200 <= result["actual_status"] < 300
            and scenario.get("type") != "negative"
        ):
            response_body = result.get("response_body")
            for future in scenarios[index:]:
                future_path = future.get("path")
                if (
                    not isinstance(future_path, str)
                    or _resource_prefix(future_path) != resource_prefix
                ):
                    continue
                future_fixtures = future.get("requires_fixture") or []
                if isinstance(future_fixtures, str):
                    future_fixtures = [future_fixtures]
                for name in future_fixtures:
                    candidates = _response_values_for_parameter(response_body, name)
                    if candidates:
                        discovered_path_fixtures.setdefault(
                            (resource_prefix, name), candidates[0]
                        )
                future_query = future.get("query_params") or {}
                if isinstance(future_query, dict):
                    for name, value in future_query.items():
                        if isinstance(value, list):
                            candidates = _response_values_for_parameter(
                                response_body, str(name)
                            )
                            if candidates:
                                discovered_query_fixtures.setdefault(
                                    (resource_prefix, str(name)), candidates
                                )

        if progress_callback is not None:
            progress_callback(index, len(scenarios), result)

    summary = {
        status: sum(
            result["status"] == status
            for result in results
        )
        for status in ("PASS", "FAIL", "ERROR", "SKIPPED")
    }
    return {
        "total": len(results),
        "duration_ms": round((time.perf_counter() - execution_started) * 1000, 2),
        "summary": summary,
        "passed": summary["PASS"],
        "failed": summary["FAIL"],
        "errors": summary["ERROR"],
        "skipped": summary["SKIPPED"],
        "results": results,
    }


def execute_scenarios(
    base_url: str,
    scenarios: list[dict[str, Any]],
    timeout: int = 15,
    progress_callback=None,
    allow_destructive: bool = False,
    path_param_fixtures: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Exécute séquentiellement une campagne avec une session réutilisée."""

    with requests.Session() as session:
        return _execute_scenarios(
            base_url=base_url,
            scenarios=scenarios,
            timeout=timeout,
            progress_callback=progress_callback,
            session=session,
            allow_destructive=allow_destructive,
            path_param_fixtures=path_param_fixtures,
        )

def execute_scenarios_from_file(
    base_url: str,
    file_path: str | Path = DEFAULT_SCENARIOS_FILE,
    timeout: int = 15,
    allow_destructive: bool = False,
    path_param_fixtures: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Charge puis exécute les derniers scénarios enregistrés."""

    scenarios = load_scenarios(file_path)

    return execute_scenarios(
        base_url=base_url,
        scenarios=scenarios,
        timeout=timeout,
        allow_destructive=allow_destructive,
        path_param_fixtures=path_param_fixtures,
    )
