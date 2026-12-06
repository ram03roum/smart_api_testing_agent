import json
from pathlib import Path

import pytest

from backend.app.executor import api_executor


def test_loads_default_generated_scenario_file():
    scenarios = api_executor.load_scenarios()

    assert len(scenarios) > 0
    assert "expected_status_candidates" in scenarios[0]
    assert all("expected_status" not in scenario for scenario in scenarios)
    assert all(scenario.get("id") for scenario in scenarios)


def test_current_file_is_used_without_upload_or_network(monkeypatch):
    monkeypatch.setattr(
        api_executor,
        "execute_request",
        lambda **kwargs: {"status_code": 200},
    )

    result = api_executor.execute_scenarios_from_file("https://example.test")
    scenarios = api_executor.load_scenarios()

    assert result["total"] == len(scenarios)


def test_execute_scenarios_adapts_expected_status_and_body(monkeypatch):
    sent_requests = []

    def fake_execute_request(**kwargs):
        sent_requests.append(kwargs)
        return {"status_code": 200}

    monkeypatch.setattr(api_executor, "execute_request", fake_execute_request)

    result = api_executor.execute_scenarios(
        "https://example.test",
        [
            {
                "id": "candidate-status",
                "method": "POST",
                "path": "/items",
                "expected_status_candidates": ["200"],
            },
            {
                "scenario": "llm-status",
                "method": "POST",
                "path": "/items",
                "json_body": ["item"],
                "headers": {"Content-Type": "application/json"},
                "expected_status": 200,
            },
            {
                "scenario": "legacy-statuses",
                "method": "GET",
                "path": "/items",
                "expected_statuses": [200, 204],
            },
        ],
    )

    assert result["passed"] == 3
    assert sent_requests[1]["json_body"] == ["item"]
    assert sent_requests[1]["headers"] == {"Content-Type": "application/json"}
    assert sent_requests[0]["session"] is sent_requests[1]["session"]
    assert result["results"][0]["status"] == "PASS"
    assert result["results"][0]["actual_status"] == 200


def test_execution_report_contains_all_four_statuses(monkeypatch):
    def fake_execute_request(**kwargs):
        if kwargs["path"] == "/timeout":
            return {"error": "request timed out"}
        status_code = 200 if kwargs["path"] == "/ok" else 500
        return {
            "url": f"https://example.test{kwargs['path']}",
            "status_code": status_code,
            "response_time_ms": 12.5,
            "content_type": "application/json",
            "body": {"ok": status_code == 200},
        }

    monkeypatch.setattr(api_executor, "execute_request", fake_execute_request)

    report = api_executor.execute_scenarios(
        "https://example.test",
        [
            {"id": "pass", "method": "GET", "path": "/ok", "expected_status": 200},
            {"id": "fail", "method": "GET", "path": "/fail", "expected_status": 200},
            {
                "id": "error",
                "method": "GET",
                "path": "/timeout",
                "expected_status": 200,
            },
            {"id": "skipped", "scenario": "missing_route"},
        ],
    )

    assert report["summary"] == {
        "PASS": 1,
        "FAIL": 1,
        "ERROR": 1,
        "SKIPPED": 1,
    }
    assert report["results"][1]["actual_status"] == 500
    assert report["results"][1]["reason"] == (
        "Statut HTTP 500 reçu ; statut(s) attendu(s) : [200]."
    )
    assert report["results"][2]["error"] == "request timed out"
    assert report["results"][3]["reason"]
    assert report["results"][0]["response_time_ms"] == 12.5
    assert report["results"][0]["response_body"] == {"ok": True}


def test_file_runner_skips_scenarios_without_route(monkeypatch):
    monkeypatch.setattr(
        api_executor,
        "load_scenarios",
        lambda file_path: [
            {"method": "GET", "path": "/items", "expected_status": 200},
            {"type": "positive", "scenario": "missing_route"},
        ],
    )
    monkeypatch.setattr(
        api_executor,
        "execute_request",
        lambda **kwargs: {"status_code": 200},
    )

    result = api_executor.execute_scenarios_from_file(
        "https://example.test",
        Path("scenarios.json"),
    )

    assert result["total"] == 2
    assert result["passed"] == 1
    assert result["skipped"] == 1
    assert "method et path" in result["results"][1]["reason"]


def test_load_scenarios_rejects_missing_scenarios_key(tmp_path):
    file_path = tmp_path / "scenarios.json"
    file_path.write_text(json.dumps({"status": "success"}), encoding="utf-8")

    with pytest.raises(ValueError, match="scenarios"):
        api_executor.load_scenarios(file_path)
