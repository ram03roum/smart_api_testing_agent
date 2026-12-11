
import json
import re
from typing import Any

from jsonschema import FormatChecker

from backend.app.generator.test_data_generator import schema_accepts_value

_FORMAT_CHECKER = FormatChecker()


def _classify_validation_error(message: str) -> str:
    text = message.lower()
    if ("status" in text or "statut" in text) and (
        "obligatoire" in text or "aucun statut" in text or "candidate" in text
    ):
        return "MISSING_EXPECTED_STATUS"
    if ("status" in text or "statut" in text) and (
        "documenté" in text or "5xx" in text or "invalide" in text
    ):
        return "INVALID_EXPECTED_STATUS"
    if "méthode" in text or "method mismatch" in text or "chemin api" in text or "path mismatch" in text:
        return "INVALID_OPERATION"
    if "manquant" in text or "absent" in text or "missing_required" in text:
        return "MISSING_REQUIRED_FIELD"
    if "type" in text:
        return "INVALID_TYPE"
    if "enum" in text or "énumération" in text:
        return "INVALID_ENUM"
    if "format" in text:
        return "INVALID_FORMAT"
    if "pattern" in text:
        return "INVALID_PATTERN"
    if "chaîne" in text:
        return "INVALID_STRING_CONSTRAINT"
    if "tableau" in text:
        return "INVALID_ARRAY_CONSTRAINT"
    if "objet" in text and "contrainte" in text:
        return "INVALID_OBJECT_CONSTRAINT"
    if "minimum" in text or "maximum" in text or "borne" in text or "contrainte" in text:
        return "INVALID_NUMERIC_CONSTRAINT"
    if "opération" in text or "operation" in text:
        return "INVALID_OPERATION"
    return "INVALID_BODY"


def _rejection(index: int, scenario: Any, reasons: list[str]) -> dict[str, Any]:
    return {
        "index": index,
        "scenario": scenario,
        "reason": reasons,
        "error_codes": list(dict.fromkeys(
            _classify_validation_error(reason) for reason in reasons
        )),
    }


def _json_request_schema(request_body: dict[str, Any]) -> dict[str, Any]:
    content = request_body.get("content", {})
    if not isinstance(content, dict):
        return {}
    media = content.get("application/json")
    if media is None:
        media = next((
            value for media_type, value in content.items()
            if media_type.endswith("+json")
        ), {})
    return media.get("schema", {}) if isinstance(media, dict) else {}



def _collect_legacy_object_violations(
    data: dict[str, Any],
    schema: dict[str, Any],
    prefix: str = ""
) -> list[dict[str, str]]:
    """
    Détecte les violations de type, required, enum
    et format présentes dans un objet JSON.
    """

    violations = []

    if not isinstance(data, dict):
        return violations

    properties = schema.get("properties", {})
    required_fields = schema.get("required", [])

    if len(data) < schema.get("minProperties", 0):
        errors.append(f"{prefix or 'body'} contient trop peu de propriétés.")
    if "maxProperties" in schema and len(data) > schema["maxProperties"]:
        errors.append(f"{prefix or 'body'} contient trop de propriétés.")
    if schema.get("additionalProperties") is False and any(
        field not in properties for field in data
    ):
        errors.append(f"{prefix or 'body'} contient une propriété non documentée.")

    # 1. Détecter les champs obligatoires manquants
    for field in required_fields:
        if field not in data:
            violations.append({
                "kind": "missing_required",
                "field": f"{prefix}{field}"
            })

    # 2. Vérifier les champs présents
    for field, value in data.items():

        field_schema = properties.get(field)

        if field_schema is None:
            continue

        field_path = f"{prefix}{field}"

        # Vérifier le type
        if not validate_value_type(value, field_schema):
            violations.append({
                "kind": "invalid_type",
                "field": field_path
            })
            continue

        # Vérifier le format OpenAPI
        if not validate_value_format(value, field_schema):
            violations.append({
                "kind": "invalid_format",
                "field": field_path
            })
            continue

        # Vérifier les valeurs enum
        allowed_values = field_schema.get("enum")

        if allowed_values is not None and value not in allowed_values:
            violations.append({
                "kind": "invalid_enum",
                "field": field_path
            })

        field_type = field_schema.get("type")

        # Vérifier les objets imbriqués
        if field_type == "object":
            violations.extend(
                collect_schema_violations(
                    value,
                    field_schema,
                    prefix=f"{field_path}."
                )
            )

        # Vérifier les éléments des tableaux
        elif field_type == "array":
            items_schema = field_schema.get("items", {})

            for index, item in enumerate(value):

                item_path = f"{field_path}[{index}]"

                # Vérifier le type de chaque élément
                if not validate_value_type(item, items_schema):
                    violations.append({
                        "kind": "invalid_type",
                        "field": item_path
                    })
                    continue

                # Vérifier le format de chaque élément
                if not validate_value_format(item, items_schema):
                    violations.append({
                        "kind": "invalid_format",
                        "field": item_path
                    })
                    continue

                # Vérifier les objets contenus dans le tableau
                if items_schema.get("type") == "object":
                    violations.extend(
                        collect_schema_violations(
                            item,
                            items_schema,
                            prefix=f"{item_path}."
                        )
                    )

    return violations


def collect_schema_violations(
    data: Any,
    schema: dict[str, Any],
    prefix: str = "",
) -> list[dict[str, str]]:
    """Recursively collect schema violations with stable field paths."""

    if not isinstance(schema, dict):
        return []
    schema_type = schema.get("type")
    field = prefix.rstrip(".") or "json_body"
    if not validate_value_type(data, schema):
        return [{"kind": "invalid_type", "field": field}]
    if not validate_value_format(data, schema):
        return [{"kind": "invalid_format", "field": field}]
    if "enum" in schema and data not in schema["enum"]:
        return [{"kind": "invalid_enum", "field": field}]

    violations: list[dict[str, str]] = []
    if schema_type in {"integer", "number"} and not schema_accepts_value(data, schema):
        violations.append({"kind": "invalid_numeric_constraint", "field": field})
    elif schema_type == "string" and not schema_accepts_value(data, schema):
        pattern = schema.get("pattern")
        kind = (
            "invalid_pattern"
            if pattern and re.search(pattern, data) is None
            else "invalid_string_constraint"
        )
        violations.append({"kind": kind, "field": field})

    if (schema_type == "object" or "properties" in schema) and isinstance(data, dict):
        properties = schema.get("properties", {})
        for required in schema.get("required", []):
            if required not in data:
                violations.append({
                    "kind": "missing_required",
                    "field": f"{prefix}{required}",
                })
        for name, value in data.items():
            if name in properties:
                violations.extend(collect_schema_violations(
                    value, properties[name], f"{prefix}{name}"
                ))
        if (
            len(data) < schema.get("minProperties", 0)
            or ("maxProperties" in schema and len(data) > schema["maxProperties"])
            or (schema.get("additionalProperties") is False and any(
                name not in properties for name in data
            ))
        ):
            violations.append({"kind": "invalid_object_constraint", "field": field})

    elif schema_type == "array" and isinstance(data, list):
        if (
            len(data) < schema.get("minItems", 0)
            or ("maxItems" in schema and len(data) > schema["maxItems"])
            or (schema.get("uniqueItems") and len({
                json.dumps(item, sort_keys=True, ensure_ascii=False) for item in data
            }) != len(data))
        ):
            violations.append({"kind": "invalid_array_constraint", "field": field})
        item_schema = schema.get("items", {})
        for index, item in enumerate(data):
            item_prefix = prefix or "json_body"
            violations.extend(collect_schema_violations(
                item, item_schema, f"{item_prefix}[{index}]"
            ))

    return violations



def validate_negative_scenario(
    scenario: dict[str, Any],
    body_schema: dict[str, Any]
) -> list[str]:
    """
    Vérifie que les anomalies réelles correspondent
    exactement aux anomalies annoncées.
    """

    errors = []

    expected = scenario.get("expected_violations")
    json_body = scenario.get("json_body")

    if not isinstance(expected, list) or not expected:
        return [
            "Un scénario négatif doit déclarer au moins "
            "une expected_violation."
        ]

    # Vérifier la structure des anomalies annoncées
    allowed_kinds = {
        "missing_required",
        "invalid_type",
        "invalid_enum",
        "invalid_format",
        "invalid_numeric_constraint",
        "invalid_string_constraint",
        "invalid_pattern",
        "invalid_array_constraint",
        "invalid_object_constraint",
    }

    for violation in expected:
        if not isinstance(violation, dict):
            errors.append("Une anomalie annoncée doit être un dictionnaire.")
            continue

        kind = violation.get("kind")
        field = violation.get("field")

        if kind not in allowed_kinds:
            errors.append(f"Type d'anomalie non supporté : {kind}")
        if not isinstance(field, str) or not field:
            errors.append("Le champ de l'anomalie est invalide.")

    if errors:
        return errors

    # Détecter les anomalies réellement présentes
    actual = collect_schema_violations(json_body, body_schema)

    # Comparer les deux listes sans dépendre de leur ordre
    expected_set = sorted(
        (item["kind"], item["field"])
        for item in expected
    )

    actual_set = sorted(
        (item["kind"], item["field"])
        for item in actual
    )

    if expected_set != actual_set:
        errors.append(
            f"Anomalies annoncées : {expected_set}. "
            f"Anomalies réellement détectées : {actual_set}."
        )

    return errors


def validate_parameter_negative(
    scenario: dict[str, Any],
    parameters: list[dict[str, Any]],
) -> list[str]:
    """Validate one intentionally invalid path/query parameter."""

    expected = scenario.get("expected_violations")
    if not isinstance(expected, list) or len(expected) != 1:
        return ["Un test négatif de paramètre doit déclarer exactement une violation."]
    violation = expected[0]
    if not isinstance(violation, dict):
        return ["La violation de paramètre doit être un objet."]
    location = violation.get("location")
    name = violation.get("field")
    kind = violation.get("kind")
    if location not in {"path", "query", "header"} or not isinstance(name, str) or not name:
        return ["La violation doit préciser un paramètre path/query/header et son nom."]

    parameter = next((
        item for item in parameters
        if item.get("in") == location and item.get("name") == name
    ), None)
    if parameter is None:
        return [f"Paramètre non documenté : {location}.{name}."]
    schema = parameter.get("schema", {})
    if kind == "invalid_type" and schema.get("type") == "string":
        return [
            "Un paramètre path/query/header est transmis comme texte; "
            "un type numérique invalide ne peut pas être représenté sur le réseau."
        ]
    values = (
        scenario.get("headers", {}) if location == "header"
        else scenario.get(f"{location}_params", {})
    )
    if not isinstance(values, dict):
        return [f"{location}_params doit être un objet."]

    if kind == "missing_required":
        if not parameter.get("required") or name in values:
            return [f"Le paramètre {name} n'est pas un paramètre requis absent."]
    else:
        if name not in values:
            return [f"Valeur du paramètre {name} manquante."]
        value = values[name]
        valid_type = validate_value_type(value, schema)
        if kind == "invalid_type" and valid_type:
            return [f"Le paramètre {name} ne viole pas son type."]
        if kind == "invalid_enum" and (
            not valid_type or "enum" not in schema or value in schema["enum"]
        ):
            return [f"Le paramètre {name} ne viole pas son enum."]
        if kind == "invalid_format" and (
            not valid_type or not schema.get("format")
            or validate_value_format(value, schema)
        ):
            return [f"Le paramètre {name} ne viole pas son format."]
        if kind == "invalid_pattern" and (
            not schema.get("pattern")
            or not isinstance(value, str)
            or re.search(schema["pattern"], value) is not None
        ):
            return [f"Le paramètre {name} ne viole pas son pattern."]
        if kind == "invalid_string_constraint" and (
            schema.get("type") != "string" or schema_accepts_value(value, schema)
        ):
            return [f"Le paramètre {name} ne viole pas sa contrainte de chaîne."]
        if kind == "invalid_numeric_constraint" and (
            schema.get("type") not in {"integer", "number"}
            or schema_accepts_value(value, schema)
        ):
            return [f"Le paramètre {name} ne viole pas sa contrainte numérique."]
        if kind not in {
            "invalid_type", "invalid_enum", "invalid_format", "invalid_pattern",
            "invalid_string_constraint", "invalid_numeric_constraint",
        }:
            return [f"Type de violation non pris en charge : {kind}."]

    errors = []
    for param in parameters:
        param_location, param_name = param.get("in"), param.get("name")
        if param_location not in {"path", "query", "header"}:
            continue
        param_values = (
            scenario.get("headers", {}) if param_location == "header"
            else scenario.get(f"{param_location}_params", {})
        )
        target_name = next((key for key in param_values if (
            key.casefold() == str(param_name).casefold()
        )), None)
        if target_name is None:
            continue
        is_target = (
            param_location == location
            and str(param_name).casefold() == name.casefold()
        )
        if is_target:
            continue
        if not schema_accepts_value(param_values[target_name], param.get("schema", {})):
            errors.append(f"Valeur involontairement invalide pour {param_location}.{param_name}.")
    return errors


def validate_scenarios(
    scenarios: list[dict[str, Any]],
    operation: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:

    accepted = []
    rejected = []

    method = operation["method"]
    path = operation["path"]

    parameters = operation.get("parameters", [])

    required_path_params = {
        parameter["name"]
        for parameter in parameters
        if parameter.get("required")
        and parameter.get("in") == "path"
    }

    required_query_params = {
        parameter["name"]
        for parameter in parameters
        if parameter.get("required")
        and parameter.get("in") == "query"
    }
    required_header_params = {
        parameter["name"] for parameter in parameters
        if parameter.get("required") and parameter.get("in") == "header"
    }

    documented_statuses = {
        str(code)
        for code in operation.get("responses", [])
    }

    # Récupérer le schéma du corps JSON
    request_body = operation.get("request_body") or {}
    body_schema = _json_request_schema(request_body)
    body_required = request_body.get("required", False)

    # Identifier les paramètres présents dans le chemin
    path_parameters = {
        part.split("}")[0]
        for part in path.split("{")[1:]
        if "}" in part
    }

    for index, scenario in enumerate(scenarios, start=1):

        errors = []
        if not isinstance(scenario, dict):
            rejected.append(_rejection(
                index, scenario, ["Le scénario doit être un dictionnaire."]
            ))
            continue
        # Check operation consistency when method and path are provided
        if scenario.get("method") and scenario["method"] != method:
            errors.append(
                f"Method mismatch: expected {method}, "
                f"received {scenario['method']}."
            )

        if scenario.get("path") and scenario["path"] != path:
            errors.append(
                f"Path mismatch: expected {path}, "
                f"received {scenario['path']}."
            )

        if not isinstance(scenario, dict):
            rejected.append({
                "index": index,
                "reason": ["Le scénario doit être un dictionnaire."]
            })
            continue

        path_params = scenario.get("path_params", {})
        query_params = scenario.get("query_params", {})
        headers = scenario.get("headers", {})

        if not isinstance(path_params, dict):
            errors.append("path_params doit être un dictionnaire.")
            path_params = {}

        if not isinstance(query_params, dict):
            errors.append("query_params doit être un dictionnaire.")
            query_params = {}
        if not isinstance(headers, dict):
            errors.append("headers doit être un dictionnaire.")
            headers = {}
        else:
            query_params = dict(query_params)

        for parameter in parameters:
            name = parameter.get("name")
            schema = parameter.get("schema", {})
            if (
                parameter.get("in") == "query"
                and schema.get("type") == "array"
                and name in query_params
                and not isinstance(query_params[name], list)
            ):
                query_params[name] = [query_params[name]]

        scenario = {**scenario, "query_params": query_params}

        # Vérifier les paramètres obligatoires
        missing_path = required_path_params - set(path_params.keys())

        if missing_path:
            errors.append(
                f"Paramètres de chemin manquants : {missing_path}"
            )

        intentionally_missing_query = {
            item.get("field")
            for item in scenario.get("expected_violations", [])
            if isinstance(item, dict)
            and item.get("location") == "query"
            and item.get("kind") == "missing_required"
        } if scenario.get("type") == "negative" else set()
        missing_query = (
            required_query_params - set(query_params.keys())
            - intentionally_missing_query
        )

        if missing_query:
            errors.append(
                f"Paramètres query manquants : {missing_query}"
            )

        header_names = {name.casefold() for name in headers}
        intentionally_missing_headers = {
            item.get("field", "").casefold()
            for item in scenario.get("expected_violations", [])
            if isinstance(item, dict)
            and item.get("location") == "header"
            and item.get("kind") == "missing_required"
        } if scenario.get("type") == "negative" else set()
        missing_headers = {
            name for name in required_header_params
            if name.casefold() not in header_names
            and name.casefold() not in intentionally_missing_headers
        }
        if missing_headers:
            errors.append(f"Paramètres header manquants : {missing_headers}")

        # Vérifier les paramètres nécessaires au chemin
        missing_placeholders = path_parameters - set(path_params.keys())

        if missing_placeholders:
            errors.append(
                f"Impossible de construire le chemin : {missing_placeholders}"
            )

        # Vérifier le statut HTTP attendu
        status_candidates = scenario.get("expected_status_candidates")
        if status_candidates is None:
            legacy_status = scenario.get("expected_status")
            status_candidates = [] if legacy_status is None else [legacy_status]
        if not isinstance(status_candidates, list) or not status_candidates:
            errors.append("Un statut HTTP attendu est obligatoire.")
        else:
            for status in status_candidates:
                if (
                    isinstance(status, bool)
                    or not str(status).isdigit()
                    or str(status) not in documented_statuses
                ):
                    errors.append(f"Statut HTTP attendu invalide ou non documenté : {status}.")
                elif str(status).startswith("5"):
                    errors.append(f"Un statut 5xx ne peut pas être attendu : {status}.")

        
        # Vérifier le corps JSON selon le type de scénario
        json_body = scenario.get("json_body")
        scenario_type = scenario.get("type", "positive")

        
        if scenario_type not in ["positive", "negative"]:
            errors.append(f"Type de scénario inconnu : {scenario_type}")

        elif scenario_type == "positive":

            if scenario.get("expected_violations", []) != []:
                errors.append(
                    "Un scénario positif ne doit pas déclarer d'anomalies."
                )

            for location, values in (
                ("path", path_params),
                ("query", query_params),
                ("header", headers),
            ):
                for name, value in values.items():
                    parameter = next(
                        (
                            item
                            for item in parameters
                            if item.get("in") == location
                            and str(item.get("name", "")).casefold() == str(name).casefold()
                        ),
                        None,
                    )
                    if parameter is None:
                        if location == "header" and str(name).casefold() == "content-type":
                            allowed_media = set(
                                (request_body.get("content") or {}).keys()
                            )
                            if value not in allowed_media:
                                errors.append(
                                    f"Content-Type non documenté : {value}."
                                )
                        else:
                            errors.append(
                                f"Paramètre {location} non documenté : {name}."
                            )
                    elif not schema_accepts_value(
                        value,
                        parameter.get("schema", {}),
                    ):
                        errors.append(
                            f"Valeur invalide pour le paramètre {name}."
                        )

            if body_required and "json_body" not in scenario:
                errors.append("Le corps de la requête est obligatoire.")

            elif "json_body" in scenario and body_schema:
                errors.extend(validate_body_value(json_body, body_schema))

        elif scenario_type == "negative":

            parameter_targeted = any(
                isinstance(item, dict) and item.get("location") in {"path", "query", "header"}
                for item in scenario.get("expected_violations", [])
            )
            if parameter_targeted:
                errors.extend(validate_parameter_negative(scenario, parameters))
                if body_required and "json_body" not in scenario:
                    errors.append("Le corps JSON obligatoire est absent.")
                elif "json_body" in scenario and body_schema:
                    errors.extend(validate_body_value(json_body, body_schema))
            elif body_schema:
                negative_errors = validate_negative_scenario(
                    scenario,
                    body_schema
                )
                errors.extend(negative_errors)
            else:
                errors.append(
                    "Impossible de vérifier les anomalies : "
                    "aucun schéma JSON disponible."
                )

        # Décision finale
        if errors:
            rejected.append(_rejection(index, scenario, errors))
        else:
            accepted.append({
                **scenario,
                "method": method,
                "path": path,
            })


    return accepted, rejected




def validate_value_type(value: Any, schema: dict[str, Any]) -> bool:
    """
    Vérifie si une valeur respecte le type défini dans OpenAPI.
    """

    expected_type = schema.get("type")

    if value is None:
        return bool(schema.get("nullable", False))

    if expected_type == "string":
        return isinstance(value, str)

    if expected_type == "integer":
        return isinstance(value, int) and not isinstance(value, bool)

    if expected_type == "number":
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
        )

    if expected_type == "boolean":
        return isinstance(value, bool)

    if expected_type == "array":
        return isinstance(value, list)

    if expected_type == "object":
        return isinstance(value, dict)

    return True


def validate_value_format(value: Any, schema: dict) -> bool:
    """
    Vérifie les formats OpenAPI numériques connus.
    Les formats non pris en charge ne sont pas rejetés.
    """

    value_format = schema.get("format")

    if value_format == "int64":
        return (
            isinstance(value, int)
            and not isinstance(value, bool)
            and -(2**63) <= value <= (2**63 - 1)
        )

    if value_format == "int32":
        return (
            isinstance(value, int)
            and not isinstance(value, bool)
            and -(2**31) <= value <= (2**31 - 1)
        )

    if value_format and isinstance(value, str):
        try:
            _FORMAT_CHECKER.check(value, value_format)
        except Exception:
            return False

    return True



def validate_object(
    data: dict[str, Any],
    schema: dict[str, Any],
    prefix: str = ""
) -> list[str]:
    """
    Vérifie récursivement un objet JSON selon un schéma OpenAPI.
    Retourne la liste des erreurs détectées.
    """

    errors = []

    if not isinstance(data, dict):
        return [f"{prefix or 'body'} doit être un objet."]

    properties = schema.get("properties", {})
    required_fields = schema.get("required", [])

    # Vérifier les champs obligatoires
    for field in required_fields:
        if field not in data:
            errors.append(
                f"Champ obligatoire manquant : {prefix}{field}"
            )

    # Vérifier les propriétés présentes
    for field, value in data.items():

        field_schema = properties.get(field)

        if field_schema is None:
            continue

        field_path = f"{prefix}{field}"

        # Vérifier le type
        if not validate_value_type(value, field_schema):
            errors.append(
                f"{field_path} doit être de type "
                f"{field_schema.get('type')}."
            )
            continue

        # Vérifier le format OpenAPI
        if not validate_value_format(value, field_schema):
            errors.append(
                f"Format {field_schema.get('format')} invalide "
                f"pour le champ {field_path}."
            )
            continue

        # Vérifier les valeurs autorisées (enum)
        allowed_values = field_schema.get("enum")

        if allowed_values is not None and value not in allowed_values:
            errors.append(
                f"{field_path} doit appartenir à {allowed_values}."
            )

        field_type = field_schema.get("type")
        if (
            not schema_accepts_value(value, field_schema)
            and not (allowed_values is not None and value not in allowed_values)
        ):
            constraint_kind = {
                "string": "de chaîne",
                "array": "de tableau",
                "object": "d'objet",
                "integer": "numériques",
                "number": "numériques",
            }.get(field_type, "du schéma")
            errors.append(
                f"Contraintes {constraint_kind} non respectées pour {field_path}."
            )

        # Vérifier les objets imbriqués
        if field_type == "object":
            errors.extend(
                validate_object(
                    value,
                    field_schema,
                    prefix=f"{field_path}."
                )
            )

        # Vérifier les éléments des tableaux
        elif field_type == "array":
            items_schema = field_schema.get("items", {})
            item_type = items_schema.get("type")

            for index, item in enumerate(value):

                item_path = f"{field_path}[{index}]"

                # Vérifier le type de chaque élément
                if item_type and not validate_value_type(
                    item, items_schema
                ):
                    errors.append(
                        f"{item_path} doit être de type {item_type}."
                    )
                    continue

                # Vérifier le format de chaque élément
                if not validate_value_format(item, items_schema):
                    errors.append(
                        f"Format {items_schema.get('format')} invalide "
                        f"pour {item_path}."
                    )
                    continue

                # Vérifier les objets contenus dans le tableau
                if item_type == "object":
                    errors.extend(
                        validate_object(
                            item,
                            items_schema,
                            prefix=f"{item_path}."
                        )
                    )

    return errors


def validate_body_value(
    value: Any,
    schema: dict[str, Any],
    prefix: str = "json_body",
) -> list[str]:
    """Valide un corps JSON d'objet, de tableau ou de valeur simple."""

    schema_type = schema.get("type")
    if not validate_value_type(value, schema):
        return [
            f"{prefix} doit être de type {schema_type}."
        ]

    if schema_type == "object" or "properties" in schema:
        return validate_object(value, schema, prefix=f"{prefix}.")

    if schema_type == "array":
        errors = []
        if len(value) < schema.get("minItems", 0):
            errors.append(f"{prefix} contient trop peu d'éléments.")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            errors.append(f"{prefix} contient trop d'éléments.")
        if schema.get("uniqueItems") and len({
            json.dumps(item, sort_keys=True, ensure_ascii=False) for item in value
        }) != len(value):
            errors.append(f"{prefix} contient des éléments dupliqués.")
        item_schema = schema.get("items", {})
        for index, item in enumerate(value):
            errors.extend(
                validate_body_value(
                    item,
                    item_schema,
                    prefix=f"{prefix}[{index}]",
                )
            )
        return errors

    if not schema_accepts_value(value, schema):
        return [f"Valeur invalide pour {prefix}."]

    return []


def validate_python_scenarios(
    scenarios: list[dict[str, Any]],
    operation: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:

    accepted = []
    rejected = []

    method = operation["method"]
    path = operation["path"]
    parameters = operation.get("parameters", [])

    parameter_map = {
        (param.get("in"), param.get("name")): param
        for param in parameters
    }

    required_path_params = {
        p["name"] for p in parameters
        if p.get("required") and p.get("in") == "path"
    }

    required_query_params = {
        p["name"] for p in parameters
        if p.get("required") and p.get("in") == "query"
    }

    path_placeholders = {
        part.split("}")[0]
        for part in path.split("{")[1:]
        if "}" in part
    }

    documented_statuses = {
        str(code) for code in operation.get("responses", [])
    }

    request_body = operation.get("request_body") or {}
    body_schema = _json_request_schema(request_body)
    body_required = request_body.get("required", False)

    for index, scenario in enumerate(scenarios, start=1):

        errors = []

        if not isinstance(scenario, dict):
            rejected.append(_rejection(
                index, scenario, ["Le scénario doit être un dictionnaire."]
            ))
            continue

        # 1. Vérifier la méthode et le chemin
        if scenario.get("method") != method:
            errors.append("Méthode HTTP incorrecte.")

        if scenario.get("path") != path:
            errors.append("Chemin API incorrect.")

        # 2. Vérifier les structures des paramètres
        path_params = scenario.get("path_params", {})
        query_params = scenario.get("query_params", {})

        if not isinstance(path_params, dict):
            errors.append("path_params doit être un dictionnaire.")
            path_params = {}

        if not isinstance(query_params, dict):
            errors.append("query_params doit être un dictionnaire.")
            query_params = {}

        # 3. Vérifier les paramètres obligatoires
        if required_path_params - set(path_params):
            errors.append("Paramètre path obligatoire manquant.")

        if required_query_params - set(query_params):
            errors.append("Paramètre query obligatoire manquant.")

        if path_placeholders - set(path_params):
            errors.append("Paramètre nécessaire au chemin manquant.")

        # 4. Vérifier le scénario du paramètre
        scenario_name = scenario.get("scenario")

        parameter_name = scenario.get("parameter")
        intentional_parameter_violation = scenario_name in {
            "invalid_type",
            "invalid_enum",
            "empty",
            "boundary",
        }

        for location, values in (
            ("path", path_params),
            ("query", query_params),
        ):
            for name, value in values.items():
                parameter = parameter_map.get((location, name))
                if parameter is None:
                    errors.append(
                        f"Paramètre {location} non documenté : {name}."
                    )
                elif not (
                    name == parameter_name
                    and intentional_parameter_violation
                ) and not schema_accepts_value(
                    value,
                    parameter.get("schema", {}),
                ):
                    errors.append(
                        f"Valeur invalide pour le paramètre {name}."
                    )

        if parameter_name is not None:

            location = None
            parameter = None

            for (param_location, param_name), param in parameter_map.items():
                if param_name == parameter_name:
                    parameter = param
                    location = param_location
                    break

            if parameter is None:
                errors.append(
                    f"Paramètre non documenté : {parameter_name}."
                )
            else:
                values = (
                    path_params if location == "path"
                    else query_params if location == "query"
                    else None
                )

                if values is None:
                    errors.append(
                        f"Emplacement non supporté : {location}."
                    )
                elif parameter_name not in values:
                    errors.append(
                        f"Valeur du paramètre {parameter_name} manquante."
                    )
                else:
                    value = values[parameter_name]
                    schema = parameter.get("schema", {})

                    is_valid_type = validate_value_type(value, schema)

                    if scenario_name == "invalid_type":
                        if is_valid_type:
                            errors.append(
                                f"{parameter_name} devrait avoir un type invalide."
                            )
                    elif scenario_name == "invalid_enum":
                        if (
                            not is_valid_type
                            or "enum" not in schema
                            or value in schema["enum"]
                        ):
                            errors.append(
                                f"{parameter_name} devrait avoir une valeur "
                                "hors énumération."
                            )
                    elif scenario_name == "empty":
                        if value != "" or schema_accepts_value(value, schema):
                            errors.append(
                                f"{parameter_name} ne viole pas minLength."
                            )
                    elif (
                        scenario_name != "boundary"
                        and not schema_accepts_value(value, schema)
                    ):
                        errors.append(
                            f"Valeur invalide pour le paramètre {parameter_name}."
                        )

                    if scenario.get("value") != value:
                        errors.append(
                            "La valeur déclarée ne correspond pas "
                            "à celle du paramètre."
                        )

        # 5. Vérifier les scénarios connus
        allowed_scenarios = {
            "valid_request",
            "valid",
            "invalid_type",
            "invalid_enum",
            "empty",
            "non_existing",
            "boundary",
            "missing_request_body",
        }

        if scenario_name not in allowed_scenarios:
            errors.append(
                f"Scénario inconnu : {scenario_name}."
            )

        # 6. Vérifier les candidats de statut HTTP
        status_candidates = scenario.get("expected_status_candidates")

        if not isinstance(status_candidates, list):
            errors.append(
                "expected_status_candidates doit être une liste."
            )
        elif not status_candidates:
            errors.append(
                "expected_status_candidates ne peut pas être vide."
            )
        else:
            for status in status_candidates:
                if str(status) not in documented_statuses:
                    errors.append(
                        f"Statut HTTP non documenté : {status}."
                    )
                elif str(status).startswith("5"):
                    errors.append(
                        f"Un statut 5xx ne peut pas être attendu : {status}."
                    )

        # 7. Vérifier le corps JSON
        json_body = scenario.get("json_body")

        if scenario_name == "missing_request_body":
            if not body_required:
                errors.append(
                    "Le corps de cette opération n'est pas obligatoire."
                )
            if json_body is not None:
                errors.append(
                    "Le scénario missing_request_body ne doit pas "
                    "contenir de json_body."
                )

        elif body_required and json_body is None:
            errors.append("Le corps JSON obligatoire est absent.")

        elif json_body is not None and body_schema:
            errors.extend(validate_body_value(json_body, body_schema))

        # 8. Décision finale
        if errors:
            rejected.append(_rejection(index, scenario, errors))
        else:
            accepted.append({
                **scenario,
                "method": method,
                "path": path,
            })

    return accepted, rejected
