"""Chargement et extraction de base d'une spécification OpenAPI JSON/YAML."""

import json
import sys
from pathlib import Path
from typing import Any

import yaml
from openapi_spec_validator import validate


_REFERENCE_KEYS = ("$ref", "$dynamicRef", "$recursiveRef")


def reject_external_refs(document: Any) -> None:
    """Refuse les références vers une URL ou un fichier.

    Le validateur OpenAPI les suivrait : un fichier envoyé au serveur pourrait
    alors lui faire appeler une adresse interne ou lire un fichier local.
    """

    pending, seen = [document], set()

    while pending:
        node = pending.pop()
        # Les alias YAML peuvent créer des cycles.
        if id(node) in seen:
            continue
        seen.add(id(node))

        if isinstance(node, dict):
            for key in _REFERENCE_KEYS:
                ref = node.get(key)
                if isinstance(ref, str) and not ref.startswith("#"):
                    raise ValueError(f"Référence externe non autorisée : {ref}")
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)


def load_specification(file_path: str | Path) -> dict[str, Any]:
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"Fichier OpenAPI introuvable : {path}")

    content = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        data = json.loads(content)
    elif path.suffix.lower() in {".yaml", ".yml"}:
        data = yaml.safe_load(content)
    else:
        raise ValueError("Format non pris en charge. Utilise .json, .yaml ou .yml.")

    if not isinstance(data, dict):
        raise ValueError("La spécification doit contenir un objet JSON/YAML.")

    reject_external_refs(data)
    validate(data)
    return data


def extract_operations(spec: dict[str, Any]) -> list[dict[str, Any]]:
    operations: list[dict[str, Any]] = []
    paths = spec.get("paths", {})
    components = spec.get("components", {}).get("schemas", {})
    http_methods = {"get", "post", "put", "patch", "delete", "options", "head", "trace"}

    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        for method, operation in path_item.items():
            if method.lower() not in http_methods or not isinstance(operation, dict):
                continue

            request_body = operation.get("requestBody")

            if request_body:
                request_body = resolve_schema_refs(
                    request_body,
                    components
                )

            operations.append(
                {
                    "method": method.upper(),
                    "path": path,
                    "operation_id": operation.get("operationId"),
                    "summary": operation.get("summary"),
                    "parameters": operation.get("parameters", []),
                    "request_body": request_body,
                    "responses": list(operation.get("responses", {}).keys()),
                }
            )

    return operations

def resolve_schema_refs(schema: dict, components: dict) -> dict:
    """
    Remplace récursivement les références $ref
    tout en conservant les autres contraintes du schéma.
    """

    if isinstance(schema, list):
        return [
            resolve_schema_refs(item, components)
            for item in schema
        ]

    if not isinstance(schema, dict):
        return schema

    if "$ref" in schema:
        ref = schema["$ref"]
        prefix = "#/components/schemas/"

        if not ref.startswith(prefix):
            raise ValueError(f"Référence non supportée : {ref}")

        schema_name = ref[len(prefix):]
        referenced_schema = components.get(schema_name)

        if referenced_schema is None:
            raise ValueError(f"Schéma introuvable : {schema_name}")

        # Résoudre d'abord le schéma référencé
        resolved = resolve_schema_refs(referenced_schema, components)

        # Conserver les autres attributs présents avec $ref
        siblings = {
            key: resolve_schema_refs(value, components)
            for key, value in schema.items()
            if key != "$ref"
        }

        # Fusionner les propriétés des deux schémas
        return merge_schemas(resolved, siblings)

    return {
        key: resolve_schema_refs(value, components)
        for key, value in schema.items()
    }


def merge_schemas(base: dict, overrides: dict) -> dict:
    """Fusionne deux schémas sans perdre leurs propriétés."""

    result = dict(base)

    for key, value in overrides.items():

        if key == "required" and key in result:
            result[key] = list(set(result[key]) | set(value))

        elif (
            key in result
            and isinstance(result[key], dict)
            and isinstance(value, dict)
        ):
            result[key] = merge_schemas(result[key], value)

        else:
            result[key] = value

    return result



def main() -> None:
    if len(sys.argv) != 2:
        print("Usage: python -m backend.app.parser.openapi_parser <fichier.json|yaml>")
        raise SystemExit(2)

    spec = load_specification(sys.argv[1])
    operations = extract_operations(spec)

    info = spec.get("info", {})
    print(f"Titre       : {info.get('title', 'Non spécifié')}")
    print(f"Version     : {info.get('version', 'Non spécifiée')}")
    print(f"OpenAPI     : {spec.get('openapi', 'Non spécifié')}")
    print(f"Opérations  : {len(operations)}")
    print("\nEndpoints détectés :")

    for item in operations:
        print(f"- {item['method']:<7} {item['path']} | réponses : {', '.join(item['responses']) or 'non spécifiées'}")


if __name__ == "__main__":
    main()
