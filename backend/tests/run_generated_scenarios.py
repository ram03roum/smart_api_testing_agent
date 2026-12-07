
import argparse
import json

from backend.app.executor.api_executor import (
    DEFAULT_SCENARIOS_FILE,
    execute_scenarios,
    load_scenarios,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Exécute les scénarios API générés."
    )
    parser.add_argument(
        "--file",
        default=str(DEFAULT_SCENARIOS_FILE),
        help="Fichier JSON contenant les scénarios.",
    )
    parser.add_argument(
        "--base-url",
        default="https://petstore3.swagger.io/api/v3",
        help="URL de base de l'API à tester.",
    )
    parser.add_argument("--timeout", type=int, default=15)
    parser.add_argument(
        "--allow-destructive",
        action="store_true",
        help="Autorise explicitement les requêtes POST, PUT, PATCH et DELETE.",
    )
    args = parser.parse_args()

    scenarios = load_scenarios(args.file)
    print(f"Scénarios à exécuter : {len(scenarios)}")

    def show_progress(index, total, result):
        detail = result.get("reason") or result.get("error") or ""
        print(
            f"[{index}/{total}] "
            f"{result['status']} | "
            f"{result.get('method', '-')} {result.get('path', '-')} | "
            f"attendu={result['expected_statuses']} | "
            f"reçu={result['actual_status']} | "
            f"{detail}",
            flush=True,
        )

    report = execute_scenarios(
        base_url=args.base_url,
        scenarios=scenarios,
        timeout=args.timeout,
        progress_callback=show_progress,
        allow_destructive=args.allow_destructive,
    )

    print("\nRésumé :")
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
