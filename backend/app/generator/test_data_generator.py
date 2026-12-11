
import json
import math
import re
from typing import Any

from jsonschema import FormatChecker


_FORMAT_CHECKER = FormatChecker()


def schema_accepts_value(value: Any, schema: dict[str, Any]) -> bool:
    """Vérifie les contraintes courantes d'un schéma de paramètre OpenAPI."""

    if value is None:
        return bool(schema.get("nullable", False))

    schema_type = schema.get("type") or (
        "object" if "properties" in schema else None
    )

    if schema_type == "string" and not isinstance(value, str):
        return False
    if schema_type == "integer" and (
        not isinstance(value, int) or isinstance(value, bool)
    ):
        return False
    if schema_type == "number" and (
        not isinstance(value, (int, float)) or isinstance(value, bool)
    ):
        return False
    if schema_type == "boolean" and not isinstance(value, bool):
        return False
    if schema_type == "array" and not isinstance(value, list):
        return False
    if schema_type == "object" and not isinstance(value, dict):
        return False

    if "enum" in schema and value not in schema["enum"]:
        return False

    if schema_type in {"integer", "number"}:
        exclusive_minimum = schema.get("exclusiveMinimum")
        minimum = schema.get("minimum")
        if exclusive_minimum is True and minimum is not None:
            if value <= minimum:
                return False
        elif (
            isinstance(exclusive_minimum, (int, float))
            and not isinstance(exclusive_minimum, bool)
        ):
            if value <= exclusive_minimum:
                return False
        elif minimum is not None and value < minimum:
            return False

        exclusive_maximum = schema.get("exclusiveMaximum")
        maximum = schema.get("maximum")
        if exclusive_maximum is True and maximum is not None:
            if value >= maximum:
                return False
        elif (
            isinstance(exclusive_maximum, (int, float))
            and not isinstance(exclusive_maximum, bool)
        ):
            if value >= exclusive_maximum:
                return False
        elif maximum is not None and value > maximum:
            return False

        value_format = schema.get("format")
        if value_format == "int32" and not -(2**31) <= value <= 2**31 - 1:
            return False
        if value_format == "int64" and not -(2**63) <= value <= 2**63 - 1:
            return False
        if "multipleOf" in schema:
            divisor = schema["multipleOf"]
            quotient = value / divisor if divisor else math.inf
            if not divisor or not math.isclose(quotient, round(quotient), rel_tol=1e-9, abs_tol=1e-9):
                return False

    if schema_type == "string":
        if len(value) < schema.get("minLength", 0):
            return False
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            return False
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            return False
        if schema.get("format"):
            try:
                _FORMAT_CHECKER.check(value, schema["format"])
            except Exception:
                return False

    if schema_type == "array":
        if len(value) < schema.get("minItems", 0):
            return False
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            return False
        item_schema = schema.get("items", {})
        if any(
            not schema_accepts_value(item, item_schema)
            for item in value
        ):
            return False
        if schema.get("uniqueItems") and len(value) != len({
            json.dumps(item, sort_keys=True, ensure_ascii=False) for item in value
        }):
            return False

    if schema_type == "object":
        if len(value) < schema.get("minProperties", 0):
            return False
        if "maxProperties" in schema and len(value) > schema["maxProperties"]:
            return False
        properties = schema.get("properties", {})
        if any(name not in value for name in schema.get("required", [])):
            return False
        if schema.get("additionalProperties") is False and any(
            name not in properties for name in value
        ):
            return False
        if any(
            key in properties
            and not schema_accepts_value(item, properties[key])
            for key, item in value.items()
        ):
            return False

    return True


def _default_valid_value(schema: dict[str, Any]) -> Any:
    for key in ("default", "example"):
        value = schema.get(key)
        if value is not None and schema_accepts_value(value, schema):
            return value

    enum_values = schema.get("enum")
    if isinstance(enum_values, list):
        preferred = schema.get("default")
        if preferred in enum_values:
            return preferred
        return next(
            (value for value in enum_values if schema_accepts_value(value, schema)),
            None,
        )

    schema_type = schema.get("type")
    if schema_type == "string":
        examples = {
            "date": "2026-11-22",
            "date-time": "2026-11-22T10:00:00Z",
            "email": "test@example.com",
            "uri": "https://example.com",
            "url": "https://example.com",
        }
        candidate = examples.get(schema.get("format"), "test")
        candidate += "a" * max(0, schema.get("minLength", 0) - len(candidate))
        if schema_accepts_value(candidate, schema):
            return candidate

    candidates = {
        "integer": [10, 0, 1, -1],
        "number": [10.5, 0, 1, -1],
        "boolean": [True, False],
        "array": [[]],
        "object": [{}],
    }.get(schema_type, [])
    return next(
        (value for value in candidates if schema_accepts_value(value, schema)),
        None,
    )


def generate_parameter_values(
    parameter: dict[str, Any]
) -> list[dict[str, Any]]:
    """
    Génère des valeurs de test selon le schéma d'un paramètre OpenAPI.
    """

    name = parameter.get("name")
    schema = parameter.get("schema", {})
    param_type = schema.get("type")

    values = []
    enum_values = schema.get("enum")

    if isinstance(enum_values, list) and enum_values:
        valid_values = list(enum_values)
        default = schema.get("default")
        if default in valid_values:
            valid_values.remove(default)
            valid_values.insert(0, default)
    else:
        valid_values = [_default_valid_value(schema)]

    # A required query array must serialize to at least one query-string
    # occurrence. requests omits an empty list, which turns [] into a missing
    # required parameter on the wire.
    if (
        param_type == "array"
        and parameter.get("required")
        and parameter.get("in") == "query"
        and (not valid_values or valid_values[0] == [])
    ):
        item_schema = schema.get("items", {})
        item_value = _default_valid_value(item_schema)
        if item_value is None and item_schema.get("type") == "string":
            item_value = "test"
        minimum = max(1, int(schema.get("minItems", 0) or 0))
        candidate = [item_value] * minimum
        if schema_accepts_value(candidate, schema):
            valid_values = [candidate]

    for value in valid_values:
        if value is not None and schema_accepts_value(value, schema):
            values.append({"scenario": "valid", "value": value})

    if param_type in {"integer", "number"}:
        if "minimum" in schema:
            boundary = schema["minimum"]
            if schema.get("exclusiveMinimum") is True:
                boundary += 1
        elif "exclusiveMinimum" in schema:
            boundary = schema["exclusiveMinimum"] + 1
        elif "maximum" in schema:
            boundary = schema["maximum"]
        elif "exclusiveMaximum" in schema:
            boundary = schema["exclusiveMaximum"] - 1
        else:
            boundary = 0

        if schema_accepts_value(boundary, schema):
            values.append({"scenario": "boundary", "value": boundary})

        if param_type == "integer":
            valid_integer = next(
                (item["value"] for item in values if item["scenario"] == "valid"),
                None,
            )
            candidates = [999999999]
            if valid_integer is not None:
                candidates.extend([valid_integer + 1, valid_integer - 1])
            non_existing = next(
                (
                    candidate
                    for candidate in candidates
                    if schema_accepts_value(candidate, schema)
                ),
                None,
            )
            if non_existing is not None:
                values.append({
                    "scenario": "non_existing",
                    "value": non_existing,
                })

        values.append({
            "scenario": "invalid_type",
            "value": "abc",
        })

    elif param_type == "string":
        empty_scenario = (
            "boundary"
            if schema_accepts_value("", schema)
            else "empty"
        )
        if not isinstance(enum_values, list) or not enum_values:
            values.append({"scenario": empty_scenario, "value": ""})
        # Path, query, and header values are strings on the HTTP wire, so a
        # numeric Python value becomes a valid string instead of an invalid
        # type. Do not generate a false negative case that cannot be encoded.

    if isinstance(enum_values, list) and enum_values and param_type == "string":
        invalid_enum = "__invalid_enum__"
        while invalid_enum in enum_values:
            invalid_enum += "_"
        values.append({"scenario": "invalid_enum", "value": invalid_enum})

    if parameter.get("in") == "path" and param_type == "string":
        # An empty path segment is routed as a trailing slash, not as a value
        # for the documented placeholder.
        values = [
            item for item in values
            if item["value"] != ""
        ]

    return [
        {
            "parameter": name,
            "location": parameter.get("in"),
            **item
        }
        for item in values
    ]
