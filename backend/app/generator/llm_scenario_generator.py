import json
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()
MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

_OMIT_FROM_PROMPT = {
    "description", "summary", "example", "examples", "externalDocs",
    "deprecated", "xml", "$comment", "title",
}


def _compact(value: Any) -> Any:
    """Retire les métadonnées verbeuses sans retirer les contraintes OpenAPI."""

    if isinstance(value, dict):
        return {
            key: _compact(child)
            for key, child in value.items()
            if key not in _OMIT_FROM_PROMPT
        }
    if isinstance(value, list):
        return [_compact(item) for item in value]
    return value


def generate_scenarios_with_llm(
    operation: dict[str, Any],
    *,
    coverage_plan: list[dict[str, str]] | None = None,
    python_scenarios: list[dict[str, Any]] | None = None,
    repair_feedback: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Génère des cas complémentaires selon les lacunes détectées."""

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise ValueError("GROQ_API_KEY est absente de l'environnement.")

    try:
        from groq import Groq
    except ImportError as error:
        raise RuntimeError(
            "Le client Groq n'est pas installé. Installez la dépendance groq."
        ) from error

    operation_json = json.dumps(
        _compact(operation), ensure_ascii=False, separators=(",", ":")
    )
    coverage_plan = coverage_plan or []
    covered = sorted({
        f"{scenario.get('scenario')}:{scenario.get('parameter', '')}"
        for scenario in (python_scenarios or [])
        if isinstance(scenario, dict)
    })
    valid_baseline = next((
        {
            key: scenario[key]
            for key in ("path_params", "query_params", "headers", "json_body")
            if key in scenario
        }
        for scenario in (python_scenarios or [])
        if isinstance(scenario, dict)
        and scenario.get("type") != "negative"
        and scenario.get("scenario") in {"valid", "valid_request"}
    ), {})
    prompt = f"""Génère des cas complémentaires pour l'opération OpenAPI suivante.
Traite chaque objectif applicable du plan, sans inventer de règles métier ni
répéter les cas Python déjà couverts. N'impose pas de variantes artificielles.
Chaque objet doit inclure type (positive ou negative), scenario, description,
path_params, query_params et headers. Pour un cas positif, réutilise les valeurs
de base ci-dessous pour tous les champs non ciblés; ne retire ni ne modifie un
champ requis sans le déclarer comme violation intentionnelle.
Un cas négatif ne doit contenir qu'une violation intentionnelle et la déclarer
dans expected_violations sous forme {{"kind":"...","field":"..."}}.
Pour une violation de paramètre, field est le nom du paramètre et ajoute
{{"location":"path|query|header"}}. Les objectifs de limite sont positifs si la
valeur respecte la borne; sinon ils sont négatifs avec une violation déclarée.
Les objectifs lower_boundary, upper_boundary, minLength_boundary, maxLength_boundary,
minItems_boundary et maxItems_boundary demandent la valeur de frontière conforme
au schéma, donc un scénario positif. parameter_combination et optional_property_absent
sont aussi positifs si toutes les contraintes restent respectées. Pour les objectifs
invalid_* et missing_required, crée un scénario négatif avec exactement la violation
correspondante. Pour nullable_value, utilise null uniquement si nullable est vrai.
Si des erreurs de validation sont fournies, corrige uniquement ces scénarios
en suivant les erreurs et conserve leurs objectifs; ne reproduis pas les cas
déjà valides.
Utilise comme kind uniquement: missing_required, invalid_type, invalid_enum,
invalid_format, invalid_pattern, invalid_numeric_constraint,
invalid_string_constraint, invalid_array_constraint ou
invalid_object_constraint.
Les cas positifs ont expected_violations vide. expected_status doit être null.
Utilise des valeurs compatibles pour tous les autres champs et retourne
uniquement {{"scenarios":[...]}} avec type, scenario, description,
path_params, query_params, headers, json_body, expected_violations,
expected_status.

Cas déjà couverts par Python: {json.dumps(covered, separators=(',', ':'))}
Valeurs de base valides produites par Python: {json.dumps(valid_baseline, ensure_ascii=False, separators=(',', ':'))}
Objectifs complémentaires à explorer: {json.dumps(coverage_plan, separators=(',', ':'))}
Erreurs de validation des scénarios à corriger (si présentes): {json.dumps(_compact(repair_feedback or []), ensure_ascii=False, separators=(',', ':'))}
Contrat OpenAPI: {operation_json}
"""

    max_tokens = max(512, min(4096, 350 + len(coverage_plan) * 180))

    client = Groq(api_key=api_key, timeout=30.0, max_retries=0)
    response = client.chat.completions.create(
        model=MODEL,
        reasoning_effort="low",
        messages=[
            {
                "role": "system",
                "content": "Retourne du JSON conforme à OpenAPI, sans expliquer.",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content
    if not content:
        raise ValueError("Le LLM n'a retourné aucun contenu.")
    if getattr(response.choices[0], "finish_reason", None) == "length":
        raise ValueError("La réponse Groq a été tronquée par la limite de tokens.")

    try:
        result = json.loads(content)
    except json.JSONDecodeError as error:
        raise ValueError("Groq a retourné un JSON invalide.") from error

    scenarios = result.get("scenarios") if isinstance(result, dict) else None
    if not isinstance(scenarios, list):
        raise ValueError("Format de réponse invalide : scenarios doit être une liste.")
    if any(not isinstance(scenario, dict) for scenario in scenarios):
        raise ValueError("Chaque élément de scenarios doit être un objet JSON.")
    return scenarios
