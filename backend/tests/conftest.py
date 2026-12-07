import pytest

from backend.app import main


@pytest.fixture(autouse=True, scope="session")
def environnement_isole(tmp_path_factory):
    """Empêche les tests d'appeler Groq ou d'écraser generated/scenarios.json."""

    fichier = tmp_path_factory.mktemp("generated") / "scenarios.json"
    enregistrer = main.save_scenarios

    with pytest.MonkeyPatch.context() as patch:
        patch.delenv("GROQ_API_KEY", raising=False)
        patch.setattr(
            main,
            "save_scenarios",
            lambda scenarios: enregistrer(scenarios, fichier),
        )
        yield
