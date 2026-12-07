
import pytest

from backend.app.executor.api_executor import execute_request

pytestmark = pytest.mark.network

BASE_URL = "https://petstore3.swagger.io/api/v3"


@pytest.fixture
def pet_response():
    """Exécute une requête GET et partage sa réponse entre les tests."""
    return execute_request(
        base_url=BASE_URL,
        method="GET",
        path="/pet/10",
    )


def test_get_pet_status(pet_response):
    """Vérifie que l'API retourne HTTP 200."""
    assert "error" not in pet_response
    assert pet_response["status_code"] == 200


def test_get_pet_response_structure(pet_response):
    """Vérifie la structure des données retournées."""
    assert "error" not in pet_response

    body = pet_response["body"]

    assert isinstance(body, dict)
    assert "id" in body
    assert isinstance(body["id"], int)

    assert "name" in body
    assert isinstance(body["name"], str)

    assert "photoUrls" in body
    assert isinstance(body["photoUrls"], list)

    assert "tags" in body
    assert isinstance(body["tags"], list)
