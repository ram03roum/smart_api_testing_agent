import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.executor import api_executor
from backend.app.parser.openapi_parser import load_specification
from backend.app.security import is_allowed_base_url

client = TestClient(main.app)


@pytest.fixture(autouse=True)
def default_allowlist(monkeypatch):
    monkeypatch.delenv("ALLOWED_BASE_URLS", raising=False)


@pytest.mark.parametrize("url", [
    "http://127.0.0.1:8000/",
    "http://localhost:8000",
    "https://petstore3.swagger.io/api/v3",
    "https://PETSTORE3.swagger.io:443/api/v3/",
])
def test_allowed_urls(url):
    assert is_allowed_base_url(url)


@pytest.mark.parametrize("url", [
    "http://169.254.169.254/",
    "http://127.0.0.1:9000",
    "http://petstore3.swagger.io/api/v3",
    "https://petstore3.swagger.io.example.test/api/v3",
    "http://user:secret@localhost:8000",
    "https://petstore3.swagger.io/api/v3?next=1",
])
def test_rejected_urls(url):
    assert not is_allowed_base_url(url)


def test_allowlist_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("ALLOWED_BASE_URLS", "https://staging.example.test/api")

    assert is_allowed_base_url("https://staging.example.test/api/")
    assert not is_allowed_base_url("http://127.0.0.1:8000")


def test_endpoint_refuses_unknown_url_without_executing(monkeypatch):
    calls = []
    monkeypatch.setattr(
        main, "execute_scenarios_from_file",
        lambda *args, **kwargs: calls.append(args),
    )

    response = client.post(
        "/api/execute-tests", json={"base_url": "http://10.0.0.5/"}
    )

    assert response.status_code == 403
    assert calls == []


@pytest.mark.parametrize("body, expected", [
    ({}, False),
    ({"allow_destructive": True}, True),
])
def test_endpoint_passes_destructive_choice(monkeypatch, body, expected):
    received = {}
    monkeypatch.setattr(
        main, "execute_scenarios_from_file",
        lambda base_url, **kwargs: received.update(kwargs) or {},
    )

    response = client.post(
        "/api/execute-tests",
        json={"base_url": "http://127.0.0.1:8000", **body},
    )

    assert response.status_code == 200
    assert received["allow_destructive"] is expected


def _scenario(method, path="/items"):
    return {"method": method, "path": path, "expected_status_candidates": ["200"]}


def test_write_methods_are_skipped_when_not_allowed(monkeypatch):
    sent = []
    monkeypatch.setattr(
        api_executor, "execute_request",
        lambda **kwargs: sent.append(kwargs["method"]) or {"status_code": 200},
    )

    report = api_executor.execute_scenarios(
        "https://example.test",
        [_scenario(method) for method in ("GET", "POST", "PUT", "PATCH", "DELETE")],
        allow_destructive=False,
    )

    assert sent == ["GET"]
    assert report["skipped"] == 4


def test_recursive_execution_is_always_skipped(monkeypatch):
    sent = []
    monkeypatch.setattr(
        api_executor, "execute_request", lambda **kwargs: sent.append(kwargs)
    )

    report = api_executor.execute_scenarios(
        "https://example.test",
        [_scenario("POST", "/api/execute-tests/")],
        allow_destructive=True,
    )

    assert sent == []
    assert report["skipped"] == 1


def test_redirects_are_not_followed():
    received = {}

    class Response:
        url = "https://example.test/items"
        status_code = 302
        headers = {}
        text = ""

        def json(self):
            raise ValueError

    class Session:
        def request(self, **kwargs):
            received.update(kwargs)
            return Response()

    result = api_executor.execute_request(
        "https://example.test", "GET", "/items", session=Session()
    )

    assert received["allow_redirects"] is False
    assert result["status_code"] == 302


@pytest.mark.parametrize("reference", [
    "http://127.0.0.1:1/internal.json",
    "file:///etc/hostname",
    "autre-fichier.json#/Schema",
])
def test_external_references_are_rejected(tmp_path, reference):
    specification = {
        "openapi": "3.0.3",
        "info": {"title": "t", "version": "1"},
        "paths": {"/items": {"get": {
            "parameters": [
                {"name": "q", "in": "query", "schema": {"$ref": reference}}
            ],
            "responses": {"200": {"description": "ok"}},
        }}},
    }
    path = Path(tmp_path / "spec.json")
    path.write_text(json.dumps(specification), encoding="utf-8")

    with pytest.raises(ValueError, match="Référence externe"):
        load_specification(path)


def test_internal_references_are_still_accepted():
    assert load_specification("examples/swagger.json")["paths"]
