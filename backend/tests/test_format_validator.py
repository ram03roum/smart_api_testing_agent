
from backend.app.generator.scenario_validator import (
    validate_value_format
)

schema = {
    "type": "integer",
    "format": "int64"
}

tests = [
    ("Valeur maximale int64", 9223372036854775807, True),
    ("Valeur minimale int64", -9223372036854775808, True),
    ("Dépassement positif", 9223372036854775808, False),
    ("Dépassement négatif", -9223372036854775809, False),
]

print("\n===== TEST FORMAT INT64 =====")

for description, value, expected in tests:
    result = validate_value_format(value, schema)

    status = "PASS" if result == expected else "FAIL"

    print(f"{status} | {description}")
    print(f"  Valeur : {value}")
    print(f"  Résultat : {result}")
