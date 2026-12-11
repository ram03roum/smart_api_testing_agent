
import json
from typing import Any

from backend.app.generator.test_data_generator import (
    generate_parameter_values,
    schema_accepts_value,
)

_VALIDATED_FORMATS = {
    "date", "date-time", "email", "hostname", "ipv4", "ipv6", "uri",
    "uri-reference", "uuid", "regex", "json-pointer", "int32", "int64",
}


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

    schema_type = schema.get("type") or (
        "object" if "properties" in schema else None
    )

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


def path_parameters_requiring_fixture(
    operation: dict[str, Any],
    path_params: dict[str, Any] | None,
) -> list[str]:
    """Find generated path values that are syntactically valid but not known
    to identify an existing resource.

    A schema-derived integer such as ``10`` is not evidence that a pet or order
    with that identifier exists. Explicit examples/defaults/enums are treated
    as fixtures supplied by the API contract.
    """

    path_params = path_params or {}
    missing_fixtures = []
    for parameter in operation.get("parameters", []):
        if not isinstance(parameter, dict) or parameter.get("in") != "path":
            continue
        name = parameter.get("name")
        if not isinstance(name, str) or name not in path_params:
            continue
        schema = parameter.get("schema", {})
        has_documented_value = (
            parameter.get("example") is not None
            or bool(parameter.get("examples"))
            or schema.get("example") is not None
            or schema.get("default") is not None
            or bool(schema.get("enum"))
        )
        if not has_documented_value:
            missing_fixtures.append(name)
    return missing_fixtures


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
        required_fixtures = path_parameters_requiring_fixture(
            operation, base_path_params
        )
        if required_fixtures:
            valid_scenario["requires_fixture"] = required_fixtures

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
                    # A schema-valid path ID can still refer to no resource.
                    # OpenAPI commonly documents 404 for this case, so accept
                    # it for a read boundary probe instead of reporting a
                    # false contract failure when the collection is empty.
                    if (
                        expected_codes == success_codes
                        and location == "path"
                        and method == "GET"
                        and "404" in {str(code) for code in responses}
                    ):
                        expected_codes = success_codes + ["404"]
                elif scenario_type == "non_existing":
                    expected_codes = (
                        ["404"]
                        if "404" in {str(code) for code in responses}
                        else success_codes + client_error_codes
                    )
                else:
                    expected_codes = client_error_codes

                parameter_scenario = {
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
                }
                if scenario_type == "valid" and location == "path":
                    required_fixtures = path_parameters_requiring_fixture(
                        operation, path_params
                    )
                    if required_fixtures:
                        parameter_scenario["requires_fixture"] = required_fixtures
                scenarios.append(parameter_scenario)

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
    """Unifie les formats de scénario et retire les doublons réels.

    Les libellés historiques de cas positifs ``valid`` et ``valid_request``
    sont traités comme le même objectif. Les cas négatifs restent distincts
    selon leur type, leur cible et les violations déclarées.
    """

    normalized = []
    seen_requests = set()
    existing_ids = {
        scenario.get("id")
        for scenario in scenarios
        if isinstance(scenario, dict) and scenario.get("id")
    }
    llm_index = 1

    for scenario in scenarios:
        if not isinstance(scenario, dict):
            raise ValueError("Chaque scénario doit être un objet JSON.")
        item = dict(scenario)
        for field in ("method", "path"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"Le champ obligatoire '{field}' est absent ou invalide.")
        if not isinstance(item.get("scenario"), str) or not item["scenario"].strip():
            raise ValueError("Le champ obligatoire 'scenario' est absent ou invalide.")
        item["method"] = item["method"].upper()
        for field in ("path_params", "query_params", "headers"):
            if field not in item:
                item[field] = {}
            if not isinstance(item[field], dict):
                raise ValueError(f"{field} doit être un objet JSON.")
        candidates = item.get("expected_status_candidates")
        if candidates is None:
            expected_status = item.pop("expected_status", None)
            candidates = [] if expected_status is None else [expected_status]
        elif not isinstance(candidates, list):
            raise ValueError("expected_status_candidates doit être une liste.")

        if any(
            isinstance(status, bool)
            or not str(status).isdigit()
            or not 100 <= int(status) <= 599
            for status in candidates
        ):
            raise ValueError("Les statuts HTTP attendus doivent être des codes compris entre 100 et 599.")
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
        test_name = str(item.get("scenario", "")).lower()
        test_goal = (
            "valid"
            if test_name in {"valid", "valid_request"}
            else test_name
        )
        if item.get("type") == "negative" and item.get("expected_violations"):
            test_goal = "violations:" + json.dumps(
                sorted(
                    item["expected_violations"],
                    key=lambda value: json.dumps(value, sort_keys=True),
                ),
                sort_keys=True,
                ensure_ascii=False,
            )
        if not isinstance(item.get("description"), str) or not item["description"].strip():
            item["description"] = test_goal.replace("_", " ").capitalize()

        request_key = json.dumps(
            [
                item.get("method"),
                item.get("path"),
                item.get("path_params", {}),
                item.get("query_params", {}),
                {
                    str(name).casefold(): value
                    for name, value in item.get("headers", {}).items()
                },
                item.get("json_body"),
                item.get("type"),
                test_goal,
                item.get("parameter"),
                sorted(
                    item.get("expected_violations", []),
                    key=lambda value: json.dumps(value, sort_keys=True),
                ),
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


def expected_status_for_scenario(
    scenario: dict[str, Any],
    operation: dict[str, Any],
) -> int | None:
    """Choisit un statut attendu documenté sans tenir compte du LLM."""

    candidates = expected_status_candidates_for_scenario(scenario, operation)
    return int(candidates[0]) if candidates else None


def expected_status_candidates_for_scenario(
    scenario: dict[str, Any],
    operation: dict[str, Any],
) -> list[str]:
    """Return all documented 2xx/4xx status codes appropriate to the case."""

    prefix = "4" if scenario.get("type") == "negative" else "2"
    return [
        str(code) for code in operation.get("responses", [])
        if len(str(code)) == 3 and str(code).startswith(prefix) and str(code).isdigit()
    ]


def llm_test_objectives(
    operation: dict[str, Any],
    python_scenarios: list[dict[str, Any]] | None = None,
) -> list[dict[str, str]]:
    """Identify contract-backed cases not already represented by Python."""

    python_scenarios = python_scenarios or []
    covered_parameter_cases = {
        (scenario.get("scenario"), scenario.get("parameter"))
        for scenario in python_scenarios
    }
    objectives: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, field: str, source: str) -> None:
        key = (kind, field)
        if key in seen:
            return
        seen.add(key)
        objectives.append({"kind": kind, "field": field, "source": source})

    for parameter in operation.get("parameters", []):
        if not isinstance(parameter, dict):
            continue
        name = str(parameter.get("name", ""))
        location = str(parameter.get("in", "query"))
        schema = parameter.get("schema", {})
        if not name or not isinstance(schema, dict):
            continue
        field = f"{location}.{name}"
        scenario_names = {
            scenario
            for scenario, parameter_name in covered_parameter_cases
            if parameter_name == name
        }
        if (
            parameter.get("required")
            and location in {"query", "header"}
            and "missing_required" not in scenario_names
        ):
            add("missing_required", field, "parameter")
        if schema.get("enum") and "invalid_enum" not in scenario_names:
            add("invalid_enum", field, "parameter")
        if schema.get("format") in _VALIDATED_FORMATS and "invalid_format" not in scenario_names:
            add("invalid_format", field, "parameter")
        if schema.get("pattern"):
            add("invalid_pattern", field, "parameter")
        if schema.get("type") in {"integer", "number"}:
            has_python_boundary = "boundary" in scenario_names
            if "minimum" in schema or "exclusiveMinimum" in schema:
                if not has_python_boundary:
                    add("lower_boundary", field, "parameter")
                add("invalid_numeric_constraint", field, "parameter")
            if ("maximum" in schema or "exclusiveMaximum" in schema) and (
                "minimum" in schema or "exclusiveMinimum" in schema
            ):
                add("upper_boundary", field, "parameter")
                add("invalid_numeric_constraint", field, "parameter")
            elif ("maximum" in schema or "exclusiveMaximum" in schema) and not has_python_boundary:
                add("upper_boundary", field, "parameter")
                add("invalid_numeric_constraint", field, "parameter")
        if schema.get("type") == "string":
            if "maxLength" in schema:
                add("invalid_string_constraint", field, "parameter")

    optional_parameters = [
        parameter for parameter in operation.get("parameters", [])
        if isinstance(parameter, dict) and not parameter.get("required")
        and parameter.get("in") in {"query", "header"}
    ]
    if len(optional_parameters) >= 2:
        names = "+".join(
            f"{parameter.get('in')}.{parameter.get('name')}"
            for parameter in optional_parameters
        )
        add("parameter_combination", names, "interaction")
    varied_parameters = [
        parameter for parameter in operation.get("parameters", [])
        if isinstance(parameter, dict)
        and parameter.get("in") in {"path", "query", "header"}
        and (
            len(parameter.get("schema", {}).get("enum", [])) > 1
            or "minimum" in parameter.get("schema", {})
            or "maximum" in parameter.get("schema", {})
        )
    ]
    if len(varied_parameters) >= 2:
        names = "+".join(
            f"{parameter.get('in')}.{parameter.get('name')}"
            for parameter in varied_parameters
        )
        add("parameter_combination", names, "interaction")

    request_body = operation.get("request_body") or {}
    content = request_body.get("content", {})
    body_schema = next(
        (
            media.get("schema", {})
            for media_type, media in content.items()
            if isinstance(media, dict)
            and (media_type == "application/json" or media_type.endswith("+json"))
        ),
        {},
    ) if isinstance(content, dict) else {}

    def walk_body(schema: Any, prefix: str = "", depth: int = 0) -> None:
        if not isinstance(schema, dict):
            return
        if schema.get("nullable"):
            add("nullable_value", prefix or "json_body", "body")
        if schema.get("enum"):
            add("invalid_enum", prefix or "json_body", "body")
        if schema.get("format") in _VALIDATED_FORMATS:
            add("invalid_format", prefix or "json_body", "body")
        if schema.get("pattern"):
            add("invalid_pattern", prefix or "json_body", "body")
        if "minLength" in schema:
            add("minLength_boundary", prefix or "json_body", "body")
        if "maxLength" in schema:
            add("maxLength_boundary", prefix or "json_body", "body")
        if "minLength" in schema or "maxLength" in schema:
            add("invalid_string_constraint", prefix or "json_body", "body")
        if "minimum" in schema or "exclusiveMinimum" in schema:
            add("lower_boundary", prefix or "json_body", "body")
            add("invalid_numeric_constraint", prefix or "json_body", "body")
        if "maximum" in schema or "exclusiveMaximum" in schema:
            add("upper_boundary", prefix or "json_body", "body")
            add("invalid_numeric_constraint", prefix or "json_body", "body")
        if schema.get("type") == "array":
            if "minItems" in schema:
                add("minItems_boundary", prefix or "json_body", "body")
                add("invalid_array_constraint", prefix or "json_body", "body")
            if "maxItems" in schema:
                add("maxItems_boundary", prefix or "json_body", "body")
                add("invalid_array_constraint", prefix or "json_body", "body")
            if schema.get("uniqueItems"):
                add("invalid_array_constraint", prefix or "json_body", "body")
            walk_body(schema.get("items", {}), f"{prefix}[0]" if prefix else "json_body[0]", depth + 1)
        if schema.get("type") == "object":
            if "minProperties" in schema or "maxProperties" in schema or schema.get("additionalProperties") is False:
                add("invalid_object_constraint", prefix or "json_body", "body")
        for name, child in schema.get("properties", {}).items():
            field = f"{prefix}.{name}" if prefix else name
            if name in schema.get("required", []):
                add("missing_required", field, "body")
            else:
                add("optional_property_absent", field, "body")
            walk_body(child, field, depth + 1)

    walk_body(body_schema)
    return objectives


def operation_needs_llm_scenarios(
    operation: dict[str, Any],
    python_scenarios: list[dict[str, Any]] | None = None,
) -> bool:
    """Compatibility helper backed by uncovered, testable objectives."""

    return bool(llm_test_objectives(operation, python_scenarios))
