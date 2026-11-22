
from backend.app.parser.openapi_parser import (
    load_specification,
    extract_operations,
)

from backend.app.generator.scenario_generator import (
    generate_scenarios,
)

from backend.app.generator.llm_scenario_generator import (
    generate_scenarios_with_llm,
)


def main():

    # 1. Charger OpenAPI
    spec = load_specification("examples/swagger.json")
    operations = extract_operations(spec)

    # 2. Sélectionner le même endpoint pour les deux générateurs
    operation = next(
    op for op in operations
    if op["method"] == "POST" and op["path"] == "/pet"
    )

    # 3. Génération classique avec Python
    python_scenarios = generate_scenarios([operation])

    # 4. Génération intelligente avec Groq
    llm_scenarios = generate_scenarios_with_llm(operation)

    # 5. Comparaison
    print("\n========== COMPARAISON ==========")

    print("\nGénérateur Python :", len(python_scenarios), "scénarios")
    print("Générateur LLM :", len(llm_scenarios), "scénarios")

    print("\n========== PYTHON ==========")

    for scenario in python_scenarios:
        print(
            scenario["scenario"],
            "|",
            scenario.get("description")
        )

    print("\n========== LLM ==========")

    for scenario in llm_scenarios:
        print(
            scenario["scenario"],
            "|",
            scenario.get("description")
        )


if __name__ == "__main__":
    main()
