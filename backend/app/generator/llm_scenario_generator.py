
import json
import os
from typing import Any

from dotenv import load_dotenv
from groq import Groq

# Charger les variables du fichier .env
load_dotenv()

API_KEY = os.getenv("GROQ_API_KEY")
MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

if not API_KEY:
    raise ValueError("GROQ_API_KEY est absente du fichier .env")

client = Groq(api_key=API_KEY)


def generate_scenarios_with_llm(
    operation: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    Utilise un LLM pour générer des scénarios de tests
    à partir d'une opération OpenAPI.
    """

    prompt = f"""
Tu es un expert en tests d'API REST.

Analyse cette opération OpenAPI :

{json.dumps(operation, indent=2, ensure_ascii=False)}


Génère des scénarios de tests pertinents :

1. Requête valide.
2. Valeurs limites.
3. Paramètres ou champs obligatoires manquants.
4. Types invalides.
5. Valeurs inexistantes ou interdites.
6. Combinaisons de paramètres si nécessaire.

Pour chaque scénario, ajoute obligatoirement un champ "type" :

- "positive" : les données respectent les contraintes OpenAPI.
- "negative" : le scénario contient volontairement une anomalie
  pour tester le rejet de la requête par l'API.

Règles importantes :
- Les tests positifs doivent respecter les contraintes OpenAPI.
- Les tests négatifs doivent contenir une violation volontaire et identifiable.
- Ne considère jamais une violation volontaire comme une erreur
  de conception du scénario.
- N'invente pas de contraintes absentes de la documentation.
- Utilise uniquement les paramètres et chemins documentés.
- Les codes HTTP attendus doivent être justifiés par la documentation.
- Si le code HTTP précis est incertain, indique null.
- Ne propose pas de requêtes destructives.
- Retourne uniquement un JSON valide.

Pour chaque scénario, ajoute obligatoirement un champ "expected_violations".

Pour les scénarios positifs :
- expected_violations doit être une liste vide [].

Pour les scénarios négatifs :
- expected_violations doit décrire toutes les anomalies volontairement introduites.
- Chaque anomalie doit contenir "kind" et "field".

Les types d'anomalies autorisés sont :

1. "missing_required" :
   Un champ obligatoire est absent du JSON.

2. "invalid_type" :
   Un champ possède un type différent de celui défini dans OpenAPI.

3. "invalid_enum" :
   Un champ contient une valeur qui n'appartient pas à son enum.

Règles supplémentaires :
- Chaque anomalie volontaire doit être déclarée.
- Ne crée pas d'autres anomalies non annoncées.
- Les autres champs doivent respecter les contraintes OpenAPI.
- N'invente pas de contraintes.
- Ne génère pas de scénario malformed_json pour le moment.
For nested fields inside arrays, always include the array index
in the expected_violations field path.
- Ne génère pas de valeurs limites numériques extrêmes
  pour les formats int32 et int64.
- Les tests de limites int32 et int64 seront générés
  séparément par le générateur Python déterministe.
- Pour les autres valeurs numériques, respecte strictement
  les contraintes OpenAPI.
  
Examples:
- For category.id, use "category.id".
- For the id of the first object in tags, use "tags[0].id".
- For the name of the second object in tags, use "tags[1].name".

Les types d'anomalies autorisés sont :

1. "missing_required" :
   Un champ obligatoire est absent du JSON.

2. "invalid_type" :
   Un champ possède un type différent de celui défini dans OpenAPI.

3. "invalid_enum" :
   Un champ contient une valeur qui n'appartient pas à son enum.

4. "invalid_format" :
   Une valeur ne respecte pas le format déclaré dans OpenAPI.


Format obligatoire :

{{
  "scenarios": [
    {{
      "type": "positive",
      "scenario": "valid",
      "description": "Description du test",
      "path_params": {{}},
      "query_params": {{}},
      "headers": {{}},
      "json_body": null,
      "expected_status": 200
    }}
  ]
}}
"""

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {
                "role": "system",
                "content": (
                    "Tu génères des scénarios de tests API "
                    "en respectant strictement OpenAPI. "
                    "Tu retournes uniquement du JSON valide."
                ),
            },
            {
                "role": "user",
                "content": prompt,
            },
        ],
        temperature=0.2,
        response_format={"type": "json_object"},
    )

    content = response.choices[0].message.content

    if not content:
        raise ValueError("Le LLM n'a retourné aucun contenu.")

    result = json.loads(content)

    scenarios = result.get("scenarios")

    if not isinstance(scenarios, list):
        raise ValueError("Format de réponse invalide : scenarios doit être une liste.")

    return scenarios
