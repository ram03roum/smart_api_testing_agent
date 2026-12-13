import json
import pytest
import sys
from types import SimpleNamespace

from backend.app.generator.scenario_generator import (
    expected_status_for_scenario,
    expected_status_candidates_for_scenario,
    generate_scenarios,
    llm_test_objectives,
    normalize_scenarios,
    operation_needs_llm_scenarios,
)
from backend.app.generator.scenario_validator import (
    validate_python_scenarios,
    validate_scenarios,
)
from backend.app.generator.llm_scenario_generator import (
    generate_scenarios_with_llm,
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
    assert generated
    rejected = []

    for operation in petstore_operations:
        operation_scenarios = [
            scenario
            for scenario in generated
            if scenario["method"] == operation["method"]
            and scenario["path"] == operation["path"]
        ]
        assert any(
            scenario["scenario"] == "valid_request"
            for scenario in operation_scenarios
        )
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


def test_normalization_preserves_distinct_test_objectives():
    base = {
        "method": "POST",
        "path": "/items",
        "path_params": {},
        "query_params": {},
        "headers": {},
        "json_body": {"name": "item"},
        "expected_status_candidates": ["201"],
        "description": "Submit an item",
    }
    normalized = normalize_scenarios([
        {**base, "scenario": "valid_request", "type": "positive"},
        {**base, "scenario": "missing_required", "type": "negative",
         "json_body": {}, "expected_violations": [
             {"kind": "missing_required", "field": "name"}
         ]},
        {**base, "scenario": "invalid_type", "type": "negative",
         "json_body": {"name": 12}, "expected_violations": [
             {"kind": "invalid_type", "field": "name"}
         ]},
    ])

    assert len(normalized) == 3
    assert len({item["id"] for item in normalized}) == 3


def test_normalization_rejects_missing_operation_identity():
    with pytest.raises(ValueError, match="method"):
        normalize_scenarios([
            {"path": "/items", "scenario": "valid", "expected_status": 200}
        ])


def test_llm_generator_requires_key_only_when_called(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        generate_scenarios_with_llm({"method": "GET", "path": "/items"})


def test_expected_status_comes_from_openapi_not_model_output():
    operation = {"responses": ["200", "422", "500"]}
    assert expected_status_for_scenario(
        {"type": "positive", "expected_status": 500}, operation
    ) == 200
    assert expected_status_for_scenario(
        {"type": "negative", "expected_status": 500}, operation
    ) == 422
    assert expected_status_for_scenario(
        {"type": "negative"}, {"responses": ["200", "500"]}
    ) is None
    assert expected_status_candidates_for_scenario(
        {"type": "positive"}, {"responses": ["200", "201", "400", "500"]}
    ) == ["200", "201"]


def test_objective_plan_uses_openapi_gaps_not_a_simple_complex_flag():
    body_schema = {
        "type": "object",
        "required": ["name"],
        "properties": {
            "name": {"type": "string", "minLength": 3, "maxLength": 12},
            "status": {"type": "string", "enum": ["active", "off"]},
            "score": {"type": "integer", "minimum": 1, "maximum": 9},
            "code": {"type": "string", "pattern": "^[A-Z]+$"},
        },
    }
    operation = {
        "method": "POST",
        "path": "/items",
        "parameters": [],
        "request_body": {
            "required": True,
            "content": {"application/json": {"schema": body_schema}},
        },
    }
    objectives = llm_test_objectives(operation, [])
    pairs = {(item["kind"], item["field"]) for item in objectives}
    assert ("missing_required", "name") in pairs
    assert ("invalid_enum", "status") in pairs
    assert ("lower_boundary", "score") in pairs
    assert ("upper_boundary", "score") in pairs
    assert ("invalid_pattern", "code") in pairs


def test_normalizer_deduplicates_same_goal_despite_description_variants():
    base = {
        "method": "GET", "path": "/items", "scenario": "valid_request",
        "type": "positive", "expected_status_candidates": ["200"],
        "description": "wording varies", "path_params": {},
        "query_params": {}, "headers": {},
    }
    result = normalize_scenarios([
        base,
        {**base, "description": "another phrasing"},
        {**base, "scenario": "read_response_schema"},
    ])
    assert len(result) == 2


def test_llm_is_reserved_for_complex_operations():
    assert not operation_needs_llm_scenarios({"parameters": []})
    assert operation_needs_llm_scenarios({
        "parameters": [],
        "request_body": {"content": {"application/json": {
            "schema": {"type": "object", "properties": {
                "pet": {"type": "object", "properties": {
                    "tags": {"type": "array", "items": {"type": "object"}}
                }}
            }}
        }}},
    })


def test_llm_prompt_is_compact_and_caps_completion(monkeypatch):
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content='{"scenarios":[]}')
            )])

    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(Groq=FakeGroq))
    result = generate_scenarios_with_llm({
        "method": "POST",
        "path": "/items",
        "summary": "verbose summary should be dropped",
        "request_body": {"content": {"application/json": {"schema": {
            "type": "string", "description": "verbose description", "minLength": 4
        }}}},
    }, coverage_plan=[{"kind": "minLength_boundary", "field": "name"}])

    assert result == []
    assert captured["max_tokens"] == 530
    prompt = captured["messages"][1]["content"]
    assert "verbose summary" not in prompt
    assert "verbose description" not in prompt
    assert "minLength" in prompt


def test_llm_generator_keeps_all_scenarios_and_reports_truncation(monkeypatch):
    response_content = '{"scenarios":[' + ','.join(['{}'] * 4) + ']}'

    class FakeCompletions:
        finish_reason = None
        content = response_content

        def create(self, **kwargs):
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content=self.content),
                finish_reason=self.finish_reason,
            )])

    completions = FakeCompletions()
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(
        Groq=lambda **kwargs: SimpleNamespace(chat=SimpleNamespace(
            completions=completions
        ))
    ))
    operation = {"method": "GET", "path": "/items"}
    assert len(generate_scenarios_with_llm(operation)) == 4

    completions.finish_reason = "length"
    with pytest.raises(ValueError, match="tronquée"):
        generate_scenarios_with_llm(operation)
    completions.finish_reason = "stop"
    completions.content = "not JSON"
    with pytest.raises(ValueError, match="JSON invalide"):
        generate_scenarios_with_llm(operation)


def test_mocked_groq_cases_validate_constraints_statuses_and_dedup(monkeypatch):
    operation = {
        "method": "POST",
        "path": "/items",
        "parameters": [],
        "responses": ["201", "400", "500"],
        "request_body": {
            "required": True,
            "content": {"application/json": {"schema": {
                "type": "object",
                "required": ["name", "status", "score"],
                "properties": {
                    "name": {"type": "string", "minLength": 2},
                    "status": {"type": "string", "enum": ["active", "off"]},
                    "score": {"type": "integer", "minimum": 0, "maximum": 10},
                },
            }}},
        },
    }
    python_cases = generate_scenarios([operation])
    python_valid = next(case for case in python_cases if case["scenario"] == "valid_request")
    response_scenarios = [
        {"type": "positive", "scenario": "valid_request", "description": "same valid case",
         "path_params": {}, "query_params": {}, "headers": {"Content-Type": "application/json"},
         "json_body": python_valid["json_body"], "expected_violations": [], "expected_status": 500},
        {"type": "negative", "scenario": "missing_required", "description": "omit name",
         "path_params": {}, "query_params": {}, "headers": {"Content-Type": "application/json"},
         "json_body": {"status": "active", "score": 3},
         "expected_violations": [{"kind": "missing_required", "field": "name"}]},
        {"type": "negative", "scenario": "invalid_enum", "description": "bad status",
         "path_params": {}, "query_params": {}, "headers": {"Content-Type": "application/json"},
         "json_body": {"name": "item", "status": "bad", "score": 3},
         "expected_violations": [{"kind": "invalid_enum", "field": "status"}]},
        {"type": "negative", "scenario": "invalid_numeric_constraint", "description": "score below minimum",
         "path_params": {}, "query_params": {}, "headers": {"Content-Type": "application/json"},
         "json_body": {"name": "item", "status": "active", "score": -1},
         "expected_violations": [{"kind": "invalid_numeric_constraint", "field": "score"}]},
    ]

    class FakeCompletions:
        def create(self, **kwargs):
            return SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content=json.dumps({"scenarios": response_scenarios})),
                finish_reason="stop",
            )])

    class FakeGroq:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(Groq=FakeGroq))
    generated = generate_scenarios_with_llm(operation, coverage_plan=[
        {"kind": "missing_required", "field": "name", "source": "body"}
    ])
    with_status = [
        {
            **case,
            "method": operation["method"],
            "path": operation["path"],
            "expected_status_candidates": expected_status_candidates_for_scenario(case, operation),
        }
        for case in generated
    ]
    accepted, rejected = validate_scenarios(with_status, operation)
    assert len(accepted) == 4, rejected
    assert not rejected
    normalized = normalize_scenarios(python_cases + accepted)
    assert len(normalized) == len(python_cases) + 3


def test_llm_negative_query_parameter_scenarios_are_validated_precisely():
    operation = {
        "method": "GET", "path": "/items", "parameters": [{
            "name": "status", "in": "query", "required": True,
            "schema": {"type": "string", "enum": ["active", "off"]},
        }], "responses": ["200", "400"],
    }
    scenarios = [
        {
            "type": "negative", "scenario": "missing_required",
            "method": "GET", "path": "/items", "path_params": {},
            "query_params": {}, "headers": {}, "json_body": None,
            "expected_status_candidates": ["400"],
            "expected_violations": [{
                "kind": "missing_required", "field": "status", "location": "query"
            }],
        },
        {
            "type": "negative", "scenario": "invalid_enum",
            "method": "GET", "path": "/items", "path_params": {},
            "query_params": {"status": "unknown"}, "headers": {},
            "expected_status_candidates": ["400"],
            "expected_violations": [{
                "kind": "invalid_enum", "field": "status", "location": "query"
            }],
        },
    ]
    accepted, rejected = validate_scenarios(scenarios, operation)
    assert len(accepted) == 2
    assert not rejected


def test_required_nullable_json_body_accepts_explicit_null():
    operation = {
        "method": "POST", "path": "/optional-value", "parameters": [],
        "responses": ["200"],
        "request_body": {"required": True, "content": {
            "application/json": {"schema": {"type": "string", "nullable": True}}
        }},
    }
    scenario = {
        "type": "positive", "scenario": "nullable_value", "method": "POST",
        "path": "/optional-value", "path_params": {}, "query_params": {},
        "headers": {}, "json_body": None, "expected_violations": [],
        "expected_status_candidates": ["200"],
    }
    accepted, rejected = validate_scenarios([scenario], operation)
    assert len(accepted) == 1
    assert not rejected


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
    assert "MISSING_EXPECTED_STATUS" in missing_status[0]["error_codes"]
    assert any(
        reason.startswith("Un statut 5xx ne peut pas être attendu")
        for reason in server_error_status[0]["reason"]
    )


def test_schema_value_validation_respects_bounds_and_string_lengths():
    assert schema_accepts_value(2, {"type": "integer", "minimum": 1})
    assert not schema_accepts_value(0, {"type": "integer", "minimum": 1})
    assert schema_accepts_value("abc", {"type": "string", "minLength": 2})
    assert not schema_accepts_value("a", {"type": "string", "minLength": 2})


def test_schema_value_validation_checks_nested_and_array_constraints():
    schema = {
        "type": "object",
        "required": ["tags"],
        "properties": {
            "tags": {
                "type": "array",
                "minItems": 2,
                "uniqueItems": True,
                "items": {"type": "string", "minLength": 2},
            }
        },
    }
    assert schema_accepts_value({"tags": ["aa", "bb"]}, schema)
    assert not schema_accepts_value({"tags": ["aa"]}, schema)
    assert not schema_accepts_value({"tags": ["aa", "aa"]}, schema)
    assert not schema_accepts_value({}, schema)
