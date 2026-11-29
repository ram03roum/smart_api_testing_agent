
import json
from typing import Any

from backend.app.generator.test_data_generator import (
    generate_parameter_values,
    schema_accepts_value,
)


def generate_value_from_schema(
    schema: dict[str, Any],
    depth: int = 0,
) -> Any:
    """Génère une valeur compatible avec un schéma OpenAPI."""

    if not isinstance(schema, dict) or depth > 10:
        return None

    # Priorité aux valeurs explicitement déclarées
    if "default" in schema:
        return schema["default"]

    if "example" in schema:
        return schema["example"]

    # Enum : choisir une valeur autorisée
    if isinstance(schema.get("enum"), list) and schema["enum"]:
        return schema["enum"][0]

    schema_type = schema.get("type")

    if schema_type == "string":
        string_format = schema.get("format")

        examples = {
            "date": "2026-11-22",
            "date-time": "2026-11-22T10:00:00Z",
            "email": "test@example.com",
            "uri": "https://example.com",
            "url": "https://example.com",
        }

        value = examples.get(string_format, "test")

        min_length = schema.get("minLength", 0)
        if isinstance(min_length, int) and len(value) < min_length:
            value = value + ("a" * (min_length - len(value)))

        return value

    if schema_type == "integer":
        minimum = schema.get("minimum", 1)

        if isinstance(minimum, (int, float)):
            return int(minimum)

        return 10

    if schema_type == "number":
        minimum = schema.get("minimum", 1)

        if isinstance(minimum, (int, float)):
            return minimum

        return 10.5

    if schema_type == "boolean":
        return True

    if schema_type == "array":
        items_schema = schema.get("items", {})
        min_items = schema.get("minItems", 1)

        if min_items == 0:
            return []

        return [
            generate_value_from_schema(items_schema, depth + 1)
        ]

    if schema_type == "object" or "properties" in schema:
        properties = schema.get("properties", {})
        result = {}

        for name, property_schema in properties.items():
            if property_schema.get("readOnly"):
                continue

            result[name] = generate_value_from_schema(
                property_schema,
                depth + 1,
            )

        return result

    return None


def get_request_body_data(
    request_body: dict[str, Any] | None,
) -> tuple[Any, str | None]:
    """Récupère un schéma JSON et génère son corps de requête."""

    if not isinstance(request_body, dict):
        return None, None

    content = request_body.get("content", {})

    if not isinstance(content, dict):
        return None, None

    # Chercher d'abord application/json
    media_type = None

    if "application/json" in content:
        media_type = "application/json"
    else:
        for candidate in content:
            if candidate.endswith("+json"):
                media_type = candidate
                break

    if media_type is None:
        return None, None

    media_schema = content[media_type].get("schema", {})

    return generate_value_from_schema(media_schema), media_type


def get_valid_parameters(
    parameters: list[dict[str, Any]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Construit les valeurs valides des paramètres obligatoires."""

    path_params = {}
    query_params = {}

    for parameter in parameters:
        if not isinstance(parameter, dict):
            continue

        if not parameter.get("required", False):
            continue

        generated_values = generate_parameter_values(parameter)

        valid_value = next(
            (
                item["value"]
                for item in generated_values
                if item.get("scenario") == "valid"
            ),
            None,
        )

        if valid_value is None:
            valid_value = generate_value_from_schema(
                parameter.get("schema", {})
            )

        location = parameter.get("in")
        name = parameter.get("name")

        if not name:
            continue

        if location == "path":
            path_params[name] = valid_value
        elif location == "query":
            query_params[name] = valid_value

    return path_params, query_params


def generate_scenarios(
    operations: list[dict[str, Any]]
) -> list[dict[str, Any]]:

    scenarios = []

    for index, operation in enumerate(operations, start=1):
        method = operation["method"]
        path = operation["path"]
        responses = operation.get("responses", [])

        success_codes = [
            code for code in responses
            if str(code).startswith("2")
        ]

        client_error_codes = [
            code for code in responses
            if str(code).startswith("4")
        ]

        validation_error_codes = [
            code for code in client_error_codes
            if str(code) in {"400", "422"}
        ]

        operation_parameters = [
            parameter
            for parameter in operation.get("parameters", [])
            if isinstance(parameter, dict)
        ]

        required_parameters = [
            parameter
            for parameter in operation_parameters
            if parameter.get("required", False)
        ]

        # Valeurs de base pour tous les paramètres obligatoires
        base_path_params, base_query_params = get_valid_parameters(
            required_parameters
        )

        request_body = operation.get("request_body")
        json_body, media_type = get_request_body_data(request_body)

        headers = {}
        if media_type:
            headers["Content-Type"] = media_type

        # 1. Scénario de requête valide
        valid_scenario = {
            "id": f"TC-{index}-01",
            "method": method,
            "path": path,
            "scenario": "valid_request",
            "description": "Envoyer une requête avec des données valides.",
            "path_params": base_path_params.copy(),
            "query_params": base_query_params.copy(),
            "headers": headers.copy(),
            "expected_status_candidates": success_codes,
        }

        if json_body is not None:
            valid_scenario["json_body"] = json_body

        scenarios.append(valid_scenario)

        # 2. Scénarios des paramètres obligatoires
        scenario_number = 2

        for parameter in operation_parameters:
            generated_values = generate_parameter_values(parameter)

            for generated_value in generated_values:
                location = generated_value["location"]
                parameter_name = generated_value["parameter"]
                value = generated_value["value"]
                scenario_type = generated_value["scenario"]

                path_params = base_path_params.copy()
                query_params = base_query_params.copy()

                if location == "path":
                    path_params[parameter_name] = value
                elif location == "query":
                    query_params[parameter_name] = value
                else:
                    continue

                if scenario_type == "valid":
                    expected_codes = success_codes
                elif scenario_type in {"invalid_type", "invalid_enum", "empty"}:
                    expected_codes = validation_error_codes or client_error_codes
                elif scenario_type == "boundary":
                    expected_codes = (
                        success_codes
                        if schema_accepts_value(
                            value,
                            parameter.get("schema", {}),
                        )
                        else client_error_codes
                    )
                elif scenario_type == "non_existing":
                    expected_codes = (
                        ["404"]
                        if "404" in {str(code) for code in responses}
                        else success_codes + client_error_codes
                    )
                else:
                    expected_codes = client_error_codes

                scenarios.append({
                    "id": f"TC-{index}-{scenario_number:02d}",
                    "method": method,
                    "path": path,
                    "scenario": scenario_type,
                    "parameter": parameter_name,
                    "value": value,
                    "description": (
                        f"Tester le paramètre {parameter_name} "
                        f"avec la valeur {value}."
                    ),
                    "path_params": path_params,
                    "query_params": query_params,
                    "headers": headers.copy(),
                    "expected_status_candidates": expected_codes,
                    **(
                        {"json_body": json_body}
                        if json_body is not None
                        else {}
                    ),
                })

                scenario_number += 1

        # 3. Scénario sans corps obligatoire
        if (
            isinstance(request_body, dict)
            and request_body.get("required")
        ):
            scenarios.append({
                "id": f"TC-{index}-{scenario_number:02d}",
                "method": method,
                "path": path,
                "scenario": "missing_request_body",
                "description": (
                    "Envoyer la requête sans son corps obligatoire."
                ),
                "path_params": base_path_params.copy(),
                "query_params": base_query_params.copy(),
                "headers": headers.copy(),
                "expected_status_candidates": (
                    validation_error_codes or client_error_codes
                ),
            })

    return scenarios


def normalize_scenarios(
    scenarios: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Unifie les statuts attendus, complète les identifiants et déduplique."""

    normalized = []
    seen_requests = set()
    existing_ids = {
        scenario.get("id")
        for scenario in scenarios
        if isinstance(scenario, dict) and scenario.get("id")
    }
    llm_index = 1

    for scenario in scenarios:
        item = dict(scenario)
        candidates = item.get("expected_status_candidates")
        if candidates is None:
            expected_status = item.pop("expected_status", None)
            candidates = [] if expected_status is None else [expected_status]
        elif not isinstance(candidates, list):
            raise ValueError("expected_status_candidates doit être une liste.")

        candidates = list(dict.fromkeys(str(status) for status in candidates))
        if not candidates:
            raise ValueError(
                f"Le scénario {item.get('scenario')} n'a aucun statut attendu."
            )
        item["expected_status_candidates"] = candidates
        item.pop("expected_status", None)
        if item.get("type") not in {"positive", "negative"}:
            is_negative = item.get("scenario") in {
                "invalid_type",
                "invalid_enum",
                "empty",
                "missing_request_body",
            } or (
                item.get("scenario") == "boundary"
                and all(status.startswith("4") for status in candidates)
            )
            item["type"] = "negative" if is_negative else "positive"

        request_key = json.dumps(
            [
                item.get("method"),
                item.get("path"),
                item.get("path_params", {}),
                item.get("query_params", {}),
                item.get("headers", {}),
                item.get("json_body"),
                sorted(item["expected_status_candidates"]),
            ],
            sort_keys=True,
            ensure_ascii=False,
        )
        if request_key in seen_requests:
            continue

        if not item.get("id"):
            scenario_id = f"LLM-{llm_index:04d}"
            while scenario_id in existing_ids:
                llm_index += 1
                scenario_id = f"LLM-{llm_index:04d}"
            item["id"] = scenario_id
            existing_ids.add(scenario_id)
            llm_index += 1

        seen_requests.add(request_key)
        normalized.append(item)

    return normalized
