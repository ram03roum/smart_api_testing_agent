
from backend.app.generator.scenario_validator import (
    validate_object,
    collect_schema_violations
)

schema = {
    "type": "object",
    "properties": {
        "id": {
            "type": "integer",
            "format": "int64"
        }
    }
}

# Test 1 : valeur maximale int64 acceptée
valid_data = {
    "id": 9223372036854775807
}

errors = validate_object(valid_data, schema)

assert not errors, f"Erreur inattendue : {errors}"
print("PASS | Valeur maximale int64 acceptée")


# Test 2 : dépassement int64 détecté
invalid_data = {
    "id": 9223372036854775808
}

violations = collect_schema_violations(invalid_data, schema)

expected = [
    {"kind": "invalid_format", "field": "id"}
]

assert violations == expected, (
    f"Violations incorrectes : {violations}"
)
print("PASS | Dépassement int64 détecté")


# Test 3 : valeur négative minimale acceptée
valid_negative = {
    "id": -9223372036854775808
}

errors = validate_object(valid_negative, schema)

assert not errors, f"Erreur inattendue : {errors}"
print("PASS | Valeur minimale int64 acceptée")


# Test 4 : dépassement négatif détecté
invalid_negative = {
    "id": -9223372036854775809
}

violations = collect_schema_violations(
    invalid_negative, schema
)

assert violations == expected, (
    f"Violations incorrectes : {violations}"
)

print("PASS | Dépassement négatif int64 détecté")

print("\nTous les tests d'intégration sont réussis.")
