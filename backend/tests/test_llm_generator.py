
from backend.app.parser.openapi_parser import (
    load_specification,
    extract_operations,
)

from backend.app.generator.llm_scenario_generator import (
    generate_scenarios_with_llm,
)


def main():
    # 1. Charger la spécification OpenAPI
    spec = load_specification("examples/swagger.json")

    # 2. Extraire les opérations
    operations = extract_operations(spec)

    # 3. Sélectionner GET /pet/{petId}
    selected_operation = next(
        operation
        for operation in operations
        if operation["method"] == "GET"
        and operation["path"] == "/pet/{petId}"
    )

    print("Opération sélectionnée :")
    print(selected_operation["method"], selected_operation["path"])

    # 4. Demander au LLM de générer les scénarios
    scenarios = generate_scenarios_with_llm(selected_operation)

    # 5. Afficher les scénarios
    print(f"\nNombre de scénarios générés : {len(scenarios)}")

    for index, scenario in enumerate(scenarios, start=1):
        print("\n" + "=" * 50)
        print(f"Scénario {index}")
        print(scenario)


if __name__ == "__main__":
    main()

