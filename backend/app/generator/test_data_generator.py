
from typing import Any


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

    # Valeur normale
    if param_type == "integer":
        values.append({
            "scenario": "valid",
            "value": 10
        })

        values.append({
            "scenario": "boundary",
            "value": 0
        })

        values.append({
            "scenario": "non_existing",
            "value": 999999999
        })

        values.append({
            "scenario": "invalid_type",
            "value": "abc"
        })

    elif param_type == "string":
        values.append({
            "scenario": "valid",
            "value": "test"
        })

        values.append({
            "scenario": "empty",
            "value": ""
        })

        values.append({
            "scenario": "invalid_type",
            "value": 123
        })

    return [
        {
            "parameter": name,
            "location": parameter.get("in"),
            **item
        }
        for item in values
    ]
