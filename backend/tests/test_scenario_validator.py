from backend.app.parser.openapi_parser import (
    load_specification,
    extract_operations,
)

from backend.app.generator.llm_scenario_generator import (
    generate_scenarios_with_llm,
)

from backend.app.generator.scenario_validator import (
    validate_scenarios,
)
import json


def display_scenarios(accepted, rejected, total):
    print("\n" + "=" * 65)
    print("              SMART API TESTING AGENT")
    print("=" * 65)

    print("\n📊 RÉSUMÉ DE LA GÉNÉRATION")
    print("-" * 65)
    print(f"  Scénarios générés  : {total}")
    print(f"  Scénarios acceptés : {len(accepted)}")
    print(f"  Scénarios rejetés  : {len(rejected)}")

    print("\n" + "=" * 65)
    print("                 SCÉNARIOS ACCEPTÉS")
    print("=" * 65)

    for index, scenario in enumerate(accepted, start=1):

        scenario_type = scenario.get("type", "").upper()
        symbol = "✓" if scenario_type == "POSITIVE" else "✗"

        print(f"\n[{index}] {symbol} {scenario.get('scenario')}")
        print("-" * 65)

        print(f"Type        : {scenario_type}")
        print(f"Description : {scenario.get('description')}")
        print(f"Méthode     : {scenario.get('method')}")
        print(f"Endpoint    : {scenario.get('path')}")
        print(f"Status prévu: {scenario.get('expected_status')}")

        print("\nCorps JSON :")
        print(json.dumps(
            scenario.get("json_body"),
            indent=4,
            ensure_ascii=False
        ))

        violations = scenario.get("expected_violations", [])

        if violations:
            print("\nViolations attendues :")
            for violation in violations:
                print(
                    f"  - {violation['kind']} : "
                    f"{violation['field']}"
                )

    print("\n" + "=" * 65)
    print("                  SCÉNARIOS REJETÉS")
    print("=" * 65)

    if not rejected:
        print("\n  Aucun scénario rejeté.")
    else:
        for index, scenario in enumerate(rejected, start=1):
            print(f"\n[{index}] {scenario.get('scenario')}")
            print(f"Raison : {scenario.get('reason')}")

    print("\n" + "=" * 65)
    print("                    FIN DU RAPPORT")
    print("=" * 65)

def main():
    spec = load_specification("examples/swagger.json")
    operations = extract_operations(spec)

    operation = next(
        op for op in operations
        # if op["method"] == "GET"
        # and op["path"] == "/pet/{petId}"
        if op["method"] == "POST"
        and op["path"] == "/pet"
    )

    print("Génération des scénarios avec Groq...")

    scenarios = generate_scenarios_with_llm(operation)
    

    # print(f"\nScénarios générés : {len(scenarios)}")

    accepted, rejected = validate_scenarios(
        scenarios,
        operation,
    )

    
    # print(f"\nScénarios acceptés : {len(accepted)}")
    # print(f"Scénarios rejetés : {len(rejected)}")

    # print("\n===== SCÉNARIOS ACCEPTÉS =====")

    # for scenario in accepted:
    #     print(scenario)

    # print("\n===== SCÉNARIOS REJETÉS =====")

    # for scenario in rejected:
    #     print(scenario["scenario"].get("scenario"))
    #     print("Raisons :", scenario["reason"])

    display_scenarios(
    accepted=accepted,
    rejected=rejected,
    total=len(scenarios))
    


if __name__ == "__main__":
    main()