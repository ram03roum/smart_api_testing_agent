import pytest

from backend.app.generator.scenario_generator import (
    generate_scenarios,
    normalize_scenarios,
)
from backend.app.generator.scenario_validator import (
    validate_python_scenarios,
    validate_scenarios,
)
from backend.app.parser.openapi_parser import (
    extract_operations,
    load_specification,
)
from backend.app.generator.test_data_generator import schema_accepts_value


@pytest.fixture
def petstore_operations():
    specification = load_specification("examples/swagger.json")
    return extract_operations(specification)


def test_query_enum_values_respect_openapi_and_cover_invalid_enum(
    petstore_operations,
):
    operation = next(
        item
        for item in petstore_operations
        if item["method"] == "GET"
        and item["path"] == "/pet/findByStatus"
    )

    scenarios = generate_scenarios([operation])
    accepted, rejected = validate_python_scenarios(scenarios, operation)

    assert not rejected
    valid_values = {
        scenario["value"]
        for scenario in accepted
        if scenario.get("parameter") == "status"
        and scenario["scenario"] == "valid"
    }
    assert valid_values == {"available", "pending", "sold"}
    assert any(
        scenario.get("scenario") == "invalid_enum"
        for scenario in accepted
    )
    assert all(
        scenario["query_params"].get("status") != "test"
        for scenario in accepted
    )


def test_generated_scenarios_validate_for_all_example_operations(
    petstore_operations,
):
    generated = generate_scenarios(petstore_operations)
    rejected = []

    for operation in petstore_operations:
        operation_scenarios = [
            scenario
            for scenario in generated
            if scenario["method"] == operation["method"]
            and scenario["path"] == operation["path"]
        ]
        _, operation_rejected = validate_python_scenarios(
            operation_scenarios,
            operation,
        )
        rejected.extend(operation_rejected)

    assert not rejected


def test_normalization_adds_ids_unifies_statuses_and_deduplicates():
    scenarios = [
        {
            "id": "TC-1-01",
            "method": "GET",
            "path": "/items",
            "path_params": {},
            "query_params": {},
            "headers": {},
            "scenario": "valid_request",
            "expected_status_candidates": ["200"],
        },
        {
            "method": "GET",
            "path": "/items",
            "path_params": {},
            "query_params": {},
            "headers": {},
            "scenario": "valid",
            "expected_status": 200,
        },
        {
            "method": "GET",
            "path": "/other",
            "path_params": {},
            "query_params": {},
            "headers": {},
            "scenario": "valid",
            "expected_status": 200,
        },
    ]

    normalized = normalize_scenarios(scenarios)

    assert len(normalized) == 2
    assert normalized[0]["id"] == "TC-1-01"
    assert normalized[0]["expected_status_candidates"] == ["200"]
    assert normalized[1]["id"] == "LLM-0001"
    assert normalized[1]["expected_status_candidates"] == ["200"]
    assert all(
        scenario["type"] in {"positive", "negative"}
        for scenario in normalized
    )
    assert all("expected_status" not in scenario for scenario in normalized)


def test_normalization_rejects_missing_expected_status():
    with pytest.raises(ValueError, match="aucun statut attendu"):
        normalize_scenarios(
            [{"method": "GET", "path": "/items", "scenario": "valid"}]
        )


def test_llm_validator_rejects_missing_and_server_error_statuses():
    operation = {
        "method": "GET",
        "path": "/items",
        "parameters": [],
        "responses": ["200", "500"],
    }
    scenario = {
        "type": "positive",
        "scenario": "valid",
        "description": "Requête valide",
        "method": "GET",
        "path": "/items",
        "path_params": {},
        "query_params": {},
        "headers": {},
        "json_body": None,
        "expected_violations": [],
    }

    _, missing_status = validate_scenarios([scenario], operation)
    _, server_error_status = validate_scenarios(
        [{**scenario, "expected_status": 500}],
        operation,
    )

    assert "Un statut HTTP attendu est obligatoire." in missing_status[0]["reason"]
    assert "Un statut 5xx ne peut pas être attendu." in server_error_status[0]["reason"]


def test_schema_value_validation_respects_bounds_and_string_lengths():
    assert schema_accepts_value(2, {"type": "integer", "minimum": 1})
    assert not schema_accepts_value(0, {"type": "integer", "minimum": 1})
    assert schema_accepts_value("abc", {"type": "string", "minLength": 2})
    assert not schema_accepts_value("a", {"type": "string", "minLength": 2})
