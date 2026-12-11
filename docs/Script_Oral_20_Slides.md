# Script Oral — Présentation Smart API Testing Agent (20 Slides)

> Durée estimée : **12 à 15 minutes** (environ 35 à 45 secondes par slide).  
> Chaque texte ci-dessous est également intégré dans les **Notes du présentateur (Speaker Notes)** du fichier PowerPoint.

---

## Slide 1 — Page de titre

Bonjour à toutes et à tous. Je vous présente aujourd'hui Smart API Testing Agent, une plateforme conçue pour automatiser de bout en bout la création, la validation et l'exécution de tests d'API REST à partir d'une simple spécification OpenAPI ou Swagger. L'originalité du projet repose sur une approche hybride : nous associons un moteur Python déterministe à un complément ciblé par LLM via Groq, le tout encadré par un validateur contractuel strict, des garde-fous de sécurité réseau, un tableau de bord web et une intégration continue avec Pytest et Schemathesis.

## Slide 2 — Contexte & Problématique

Pourquoi ce projet ? Sur un projet d'API, écrire manuellement tous les tests positifs, négatifs et limites prend énormément de temps, et les tests dérivent vite quand la spécification évolue. À l'inverse, confier toute la génération à un LLM seul pose trois problèmes : les hallucinations sur le contrat, la latence et le coût sur les cas simples, et le manque de reproductibilité. Notre solution combine le meilleur des deux mondes : Python génère d'abord la base déterministe, détecte précisément ce qui manque, et ne sollicite le LLM que pour combler ces lacunes, avant qu'un validateur strict ne filtre chaque scénario.

## Slide 3 — Périmètre & Principes de Sécurité

Le document PROJECT_SCOPE.md cadre strictement le périmètre de cette première version. Nous couvrons l'ensemble de la chaîne fonctionnelle : parsing OpenAPI, génération hybride, validation, exécution et visualisation. En revanche, nous excluons volontairement les tests de charge, l'auto-réparation de code cible et surtout l'exécution de code généré par LLM : le modèle ne produit que des objets JSON déclaratifs. À droite figurent nos cinq piliers de sécurité, notamment la protection anti-SSRF sur les références externes et la liste blanche d'URL autorisées.

## Slide 4 — Architecture & Composants UML

Voici le diagramme de composants UML du système. À gauche, l'interface web frontend/index.html communique en HTTP/JSON avec notre passerelle FastAPI main.py. Au centre, le backend est structuré en packages indépendants : security.py pour le filtrage d'URL, parser/openapi_parser.py pour l'analyse de contrat, le package generator/ regroupant quatre modules complémentaires, et executor/api_executor.py pour la campagne HTTP. Les résultats sont persistés localement dans generated/scenarios.json et latest-execution-report.json, tandis que coverage.json et htmlcov/ alimentent l'onglet de couverture.

## Slide 5 — Stack Technologique : Où et Comment

Ce tableau récapitule exactement quels outils sont utilisés, à quel endroit du code et dans quel but. Côté API et validation, FastAPI s'appuie sur Pydantic et python-multipart pour l'upload OpenAPI. Pour l'analyse des schémas, PyYAML et openapi-spec-validator vérifient la structure, complétés par jsonschema.FormatChecker. Pour l'IA, le SDK Groq pilote Llama 3.3 70B en mode JSON strict. Côté exécution, Requests réutilise une Session unique sans redirections. Enfin, la qualité repose sur Pytest, pytest-cov, Schemathesis avec Hypothesis en ASGI et GitHub Actions.

## Slide 6 — Cas d'Utilisation UML

Sur ce diagramme de cas d'utilisation UML, on distingue quatre acteurs. L'Ingénieur QA ou développeur interagit via le navigateur ou la CLI pour analyser une spec, lancer la génération hybride, exécuter la campagne et consulter le tableau de bord. La génération inclut systématiquement la validation et la normalisation, et s'étend vers l'API Groq uniquement lorsque des lacunes existent. De même, l'exécution inclut les contrôles de sécurité URL et méthodes, et s'étend vers la découverte dynamique de fixtures. Enfin, l'acteur CI GitHub Actions exécute automatiquement la suite Pytest et le fuzzing de contrat Schemathesis.

## Slide 7 — Diagramme de Classes UML

Le diagramme de classes illustre l'architecture de données du projet. Chaque module Python encapsule une responsabilité claire autour de trois structures centrales : Operation extraite d'OpenAPI, Scenario normalisé (identifié TC-* ou LLM-*), et ExecutionReport contenant la synthèse et le détail par ScenarioResult. On retrouve également le modèle Pydantic ExecuteTestsRequest qui verrouille les paramètres d'entrée de l'endpoint d'exécution.

## Slide 8 — Parsing OpenAPI & Anti-SSRF

La première étape du pipeline est le parsing OpenAPI dans openapi_parser.py. Un point critique ici est la sécurité : un validateur OpenAPI standard suit automatiquement les références externes, ce qui exposerait le serveur à des attaques SSRF ou de lecture de fichiers locaux. Notre fonction reject_external_refs inspecte donc tout l'arbre avant validation et bloque toute référence ne commençant pas par dièse. Ensuite, extract_operations normalise chaque route et résout récursivement les $ref internes vers components/schemas en fusionnant les propriétés requises.

## Slide 9 — Génération Déterministe Python

En deuxième étape, le générateur déterministe Python produit la couverture de base en quelques millisecondes. test_data_generator.py génère des valeurs valides, des bornes et des cas négatifs réalistes sur le fil HTTP : par exemple, il évite de générer un type invalide sur un paramètre query de type string, car tout devient du texte dans une URL. scenario_generator.py assemble ensuite les scénarios TC-i-01, TC-i-02, ignore les champs readOnly dans les corps JSON, et marque avec requires_fixture les paramètres de chemin synthétiques dépourvus d'exemple dans la spécification.

## Slide 10 — Plan de Lacunes & LLM Groq

C'est ici que l'intelligence artificielle intervient de manière ciblée et maîtrisée. La fonction llm_test_objectives inspecte les contraintes OpenAPI que Python n'a pas encore testées : formats complexes, patterns regex, propriétés optionnelles absentes ou combinaisons de paramètres. Si une route simple est déjà couverte, le LLM n'est même pas appelé. Lorsqu'il est appelé, le contrat est compacté pour économiser les tokens, la température est fixée à 0.1 en mode JSON strict, et en cas de limite de débit HTTP 429, FastAPI attend le délai Retry-After s'il reste sous 15 secondes, sinon il conserve proprement les cas Python.

## Slide 11 — Validation Contractuelle & Réparation

Chaque scénario généré passe ensuite par scenario_validator.py. Pour les cas négatifs sur le corps JSON, notre validateur ne fait pas confiance au LLM : collect_schema_violations parcourt récursivement le JSON produit pour recenser les anomalies réelles et exige une égalité exacte avec les violations déclarées par le LLM. De même, aucun scénario ne peut attendre un code 5xx ou un statut absent d'OpenAPI. Si des scénarios LLM sont rejetés, main.py envoie jusqu'à 10 erreurs ciblées au modèle pour une unique passe de correction automatique.

## Slide 12 — Diagramme de Séquence : Génération

Ce diagramme de séquence UML retrace l'orchestration complète de POST /api/generate-tests. D'abord, le parseur charge et valide la spécification. Ensuite, Python génère et valide les cas déterministes pour toutes les opérations. Puis, dans une boucle par opération, l'orchestrateur calcule le coverage_plan : si des lacunes existent, il interroge Groq avec gestion du retry 429, prépare les statuts OpenAPI, valide les sorties et déclenche si besoin l'appel de réparation. En fin de boucle, tous les scénarios acceptés sont normalisés, dédupliqués et sauvegardés dans generated/scenarios.json.

## Slide 13 — Normalisation & Déduplication

Avant l'enregistrement final, la fonction normalize_scenarios fusionne les scénarios Python et LLM. Elle uniformise les statuts attendus en listes de chaînes, attribue des identifiants LLM-0001 aux cas générés par l'IA, et calcule une empreinte JSON canonique pour éliminer les doublons réels — même si les descriptions textuelles diffèrent — tout en préservant les scénarios qui ciblent des violations ou des paramètres distincts.

## Slide 14 — Sécurité Réseau & Garde-fous

Lorsqu'on passe à l'exécution, la sécurité est prioritaire. security.py normalise l'URL cible et bloque toute requête comportant des identifiants, des paramètres ou un hôte absent de la liste blanche ALLOWED_BASE_URLS. Ensuite, dans api_executor.py, cinq garde-fous sont vérifiés avant chaque appel réseau : présence des statuts attendus, résolution des fixtures requises, interdiction absolue d'appeler /api/execute-tests de manière récursive, blocage par défaut des méthodes d'écriture sauf si allow_destructive vaut true, et désactivation des redirections HTTP.

## Slide 15 — Exécution & Découverte de Fixtures

Ce diagramme de séquence détaille POST /api/execute-tests. Après le contrôle d'allowlist, l'exécuteur charge generated/scenarios.json et réutilise une même requests.Session sur toute la campagne. Un mécanisme clé est la découverte dynamique de fixtures : lorsqu'un GET positif réussit en 2xx, _response_values_for_parameter extrait les identifiants ou valeurs de tableau depuis la réponse JSON et les injecte dans les scénarios suivants partageant le même préfixe de ressource. Les cas négatifs conservent toutefois leurs valeurs invalides intactes. Le rapport est ensuite écrit dans generated/latest-execution-report.json.

## Slide 16 — Cycle de Vie & Verdicts

Ce diagramme d'états-transitions résume le cycle de vie complet d'un scénario : génération, validation, éventuelle réparation LLM, normalisation, puis exécution. À l'issue de l'exécution, l'exécuteur distingue quatre statuts afin de ne jamais mélanger un bug d'API avec un problème d'infrastructure ou de garde-fou : PASS quand le statut correspond au contrat, FAIL quand l'API répond un code inattendu, ERROR en cas d'erreur réseau ou de format, et SKIPPED lorsque le test est écarté préventivement.

## Slide 17 — Interface Web & Observabilité

L'interface utilisateur dans frontend/index.html est volontairement légère : 283 lignes de HTML, CSS et JavaScript pur, servies directement par FastAPI. Elle offre le glisser-déposer de fichier Swagger, un vérificateur de santé /health, et sept onglets couvrant la génération, la validation, l'exécution, l'historique local et la couverture du code. On y trouve aussi un estimateur transparent du gain de temps basé sur une référence manuelle saisie par l'utilisateur.

## Slide 18 — Qualité, Schemathesis & CI/CD

Sur le plan de l'assurance qualité, le projet repose sur trois filets de sécurité complémentaires. D'abord, la suite Pytest avec isolation stricte dans conftest.py : elle coupe la clé Groq et redirige l'écriture de fichiers vers un dossier temporaire, tout en excluant par défaut les tests réseau. Ensuite, Schemathesis couplé à Hypothesis teste directement le contrat OpenAPI de notre propre serveur FastAPI en mémoire via ASGI, avec des garde-fous dans schemathesis.toml. Enfin, le workflow GitHub Actions tests.yml exécute l'ensemble sur chaque push et pull request sous Python 3.12.

## Slide 19 — Métriques Observées & Couverture

Voici les métriques réelles mesurées dans le dépôt. À gauche, le graphique pytest-cov montre une couverture globale de 73,2 %, bien au-dessus du seuil de 60 %, avec 95 % sur la sécurité, 88,6 % sur le client LLM et 84,9 % sur le générateur de scénarios. À droite, la campagne générée sur la spécification d'exemple produit 75 scénarios — 63 déterministes et 12 complémentaires via LLM — exécutés en 3,32 secondes avec zéro erreur technique, 19 réussites, 3 échecs contractuels détectés et 53 cas ignorés par les protections non destructives.

## Slide 20 — Feuille de Route & Conclusion

Pour conclure, deux modules sont déjà pré-positionnés sur la feuille de route : backend/app/agent pour orchestrer une boucle réflexive avec LangGraph, et backend/app/analyzer pour approfondir l'analyse des réponses et distinguer un vrai bug de l'API d'un test mal formulé. En résumé, Smart API Testing Agent démontre comment intégrer un LLM de façon fiable, économique et sécurisée dans un outillage de test logiciel industriel. Merci pour votre attention, je suis disponible pour répondre à vos questions.
