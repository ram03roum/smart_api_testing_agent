"""Tests de contrat OpenAPI de l'agent, exécutés en processus via ASGI."""

import schemathesis
from hypothesis import HealthCheck, settings

from backend.app.main import app

schema = schemathesis.openapi.from_asgi("/openapi.json", app)


@schema.parametrize()
@settings(
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.filter_too_much],
)
def test_api_contract(case) -> None:
    case.call_and_validate()
