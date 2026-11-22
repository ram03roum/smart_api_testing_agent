
from backend.app.parser.openapi_parser import (
    load_specification,
    extract_operations
)

spec = load_specification("examples/swagger.json")
operations = extract_operations(spec)

for operation in operations:
    if operation["method"].upper() == "POST" and operation["path"] == "/pet":

        print("\n===== SCHÉMA POST /pet =====")

        request_body = operation.get("request_body") or {}

        content = request_body.get("content", {})
        json_content = content.get("application/json", {})
        schema = json_content.get("schema", {})

        print(schema)

        print("\n===== CONTRAINTES DÉTECTÉES =====")

        def display_constraints(schema, prefix=""):
            if not isinstance(schema, dict):
                return

            constraints = [
                "minimum",
                "maximum",
                "exclusiveMinimum",
                "exclusiveMaximum",
                "minLength",
                "maxLength",
                "minItems",
                "maxItems",
                "format",
                "enum"
            ]

            for constraint in constraints:
                if constraint in schema:
                    print(
                        f"{prefix or 'root'} -> "
                        f"{constraint}: {schema[constraint]}"
                    )

            properties = schema.get("properties", {})

            for name, child_schema in properties.items():
                display_constraints(
                    child_schema,
                    f"{prefix}.{name}" if prefix else name
                )

            items = schema.get("items")

            if items:
                display_constraints(
                    items,
                    f"{prefix}[]"
                )

        display_constraints(schema)
