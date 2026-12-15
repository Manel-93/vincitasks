# Rapport de TP – CI/CD M1

Nom(s) :
Dépôt :

## Jour 1 – Contrôle des changements et premier pipeline
- Règles de protection choisies et justification :
- Preuve du refus de push direct (capture) :
- Durée du pipeline avant / après cache (étape `pip install`, job Tests Python 3.12) :

| Exécution | Durée de `pip install` |
|---|---|
| Sans cache | … s |
| Avec cache – 1er passage (cache miss, le cache est créé) | … s |
| Avec cache – 2e passage (cache hit) | … s |

- Industrialisation du pipeline (TP 1C) :
  - Job `Lint (ruff)` puis job `Tests` (`needs: lint`) en matrice Python 3.11 / 3.12 (`fail-fast: false` pour voir le résultat des deux versions).
  - Rapport JUnit archivé pour chaque version avec `actions/upload-artifact@v4` et `if: always()` (disponible même si les tests échouent).
  - Cache pip activé via `actions/setup-python@v5` (`cache: pip`, clé basée sur `requirements-dev.txt`).
  - Ruleset `main` : *Require status checks to pass* avec `Lint (ruff)`, `Tests (Python 3.11)`, `Tests (Python 3.12)` + *Require branches to be up to date before merging*.
  - Preuve qu'une PR avec un test cassé ne peut pas être fusionnée (capture) :
  - Badge CI ajouté en haut du README ; bloc `concurrency` (`cancel-in-progress: true`) pour annuler les exécutions obsolètes d'une même branche.
- Difficultés rencontrées :

## Jour 2 – Build, versionnement et déploiement continu

## Jour 3 – Sécurité dans le pipeline (secrets, SAST, SCA)

## Jour 4 – DAST, non-régression, performance du pipeline
La liste des règles activées sur main avec une phrase de justification par règle :

Require a pull request before merging : empêche tout push direct non relu sur la branche principale et impose un passage par une PR traçable.

Dismiss stale pull request approvals when new commits are pushed : garantit qu'une approbation donnée sur une ancienne version du code est annulée si de nouveaux commits sont ajoutés.

Require review from Code Owners (si binôme) : oblige la validation d'un référent désigné avant toute modification des fichiers critiques comme les workflows CI.

Require conversation resolution before merging : assure que toutes les remarques formulées lors de la revue ont été traitées avant la fusion.

Restrict deletions : protège la branche main contre toute suppression accidentelle ou malveillante.

Block force pushes : interdit la réécriture de l'historique Git sur main, préservant la traçabilité des commits.

Bypass list vide : garantit qu'aucun compte ne peut contourner les règles de contrôle, même dans l'urgence