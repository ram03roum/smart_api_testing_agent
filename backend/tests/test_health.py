import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app import main

client = TestClient(main.app)


def test_health_check() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_latest_execution_report_documents_missing_file(monkeypatch, tmp_path):
    monkeypatch.setattr(
        main,
        "LATEST_EXECUTION_FILE",
        tmp_path / "latest-execution-report.json",
    )

    response = client.get("/api/latest-execution-report")

    assert response.status_code == 404
    assert "404" in main.app.openapi()["paths"][
        "/api/latest-execution-report"
    ]["get"]["responses"]
    assert "500" in main.app.openapi()["paths"][
        "/api/latest-execution-report"
    ]["get"]["responses"]


def test_generation_returns_python_cases_when_groq_is_rate_limited(
    monkeypatch, tmp_path
):
    specification = Path("examples/swagger.json").read_bytes()
    monkeypatch.setattr(main.tempfile, "tempdir", str(tmp_path))
    monkeypatch.setattr(main, "save_scenarios", lambda scenarios: None)

    def rate_limited(operation, **kwargs):
        error = RuntimeError("429 rate limit")
        error.status_code = 429
        raise error

    monkeypatch.setattr(main, "generate_scenarios_with_llm", rate_limited)
    response = client.post(
        "/api/generate-tests",
        files={"file": ("swagger.json", specification, "application/json")},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["generation_summary"]["python_accepted"] > 0
    assert data["generation_summary"]["llm_errors"] > 0
    assert data["generation_summary"]["llm_operations_processed"] == 15
    assert data["generation_summary"]["llm_skipped"] == 4
    assert data["generation_summary"]["python_generation_ms"] >= 0
    assert data["generation_summary"]["python_validation_ms"] >= 0
    assert data["generation_summary"]["total_generation_ms"] >= 0
    assert any(
        item["category"] == "RATE_LIMITED"
        for item in data["validation_details"]["llm_errors"]
    )


def test_groq_retry_waits_only_for_provider_retry_after(monkeypatch):
    calls = []
    waits = []

    def fake_generate(operation, **kwargs):
        calls.append(operation)
        if len(calls) == 1:
            error = RuntimeError("429")
            error.status_code = 429
            error.response = SimpleNamespace(headers={"retry-after": "0.01"})
            raise error
        return [{"scenario": "complement"}]

    async def fake_sleep(delay):
        waits.append(delay)

    monkeypatch.setattr(main, "generate_scenarios_with_llm", fake_generate)
    monkeypatch.setattr(main.asyncio, "sleep", fake_sleep)
    result = asyncio.run(main._generate_scenarios_with_retry(
        {"method": "GET"}, [], []
    ))

    assert len(calls) == 2
    assert waits == [pytest.approx(0.26)]
    assert result == [{"scenario": "complement"}]
    assert main._retry_after_seconds(
        RuntimeError("Please try again in 7.3275s")
    ) == pytest.approx(7.3275)
