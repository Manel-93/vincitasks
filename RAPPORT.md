# Rapport de TP – CI/CD M1

Dépôt : https://github.com/Manel-93/vincitasks

## Jour 1 – Contrôle des changements et premier pipeline
- Règles de protection choisies et justification (ruleset « Protection main ») :

Require a pull request before merging : empêche tout push direct non relu sur la branche principale et impose un passage par une PR traçable.

Dismiss stale pull request approvals when new commits are pushed : garantit qu'une approbation donnée sur une ancienne version du code est annulée si de nouveaux commits sont ajoutés.

Require review from Code Owners (si binôme) : oblige la validation d'un référent désigné avant toute modification des fichiers critiques comme les workflows CI.

Require conversation resolution before merging : assure que toutes les remarques formulées lors de la revue ont été traitées avant la fusion.

Restrict deletions : protège la branche main contre toute suppression accidentelle ou malveillante.

Block force pushes : interdit la réécriture de l'historique Git sur main, préservant la traçabilité des commits.

Bypass list vide : garantit qu'aucun compte ne peut contourner les règles de contrôle, même dans l'urgence.

![Ruleset « Protection main » actif, bypass list vide](docs/captures/08-ruleset-protection-main.png)

Require status checks to pass (ajouté au TP 1C) : une PR ne peut être fusionnée que si `Lint (ruff)`, `Tests (Python 3.11)` et `Tests (Python 3.12)` sont verts, ce qui fait du pipeline un contrôle bloquant et non plus seulement informatif.

Require branches to be up to date before merging : oblige la branche de la PR à intégrer les derniers commits de main avant fusion, pour que les tests aient été exécutés sur le code tel qu'il sera réellement après le merge.

- Preuve du refus de push direct (capture) : le `git push` direct sur `main` est rejeté par GitHub (`GH013: Repository rule violations` – *Changes must be made through a pull request*).

![Push direct sur main refusé par le ruleset](docs/captures/01-refus-push-direct.png)

- Vérifications locales avant push : environnement virtuel Python 3.12, `ruff check` et `pytest` exécutés en local (6 tests au départ, puis 9 après l'ajout de la priorité des tâches sur `feat/priorite-taches`).

![Installation du venv et tests locaux (6 passed)](docs/captures/02-tests-locaux-venv.png)

![ruff et pytest en local sur feat/priorite-taches (9 passed)](docs/captures/03-lint-tests-locaux-priorite.png)

- Premier pipeline (PR #3, `ci/premier-pipeline`) : le premier run (CI #1) a échoué à l'étape `pytest` ; après correction (restauration de `routes.py` et ajout de `priority` dans `db.py`), le run suivant (CI #2) est passé au vert.

![Échec de l'étape pytest dans le job test](docs/captures/04-ci-echec-pytest.png)

![Annotations du run en échec : exit code 1](docs/captures/05-ci-echec-annotations.png)

![Run #1 en échec puis run #2 en succès](docs/captures/06-ci-echec-puis-succes.png)

- Durée du pipeline avant / après cache (étape `pip install`, job Tests Python 3.12) :

| Exécution | Durée de `pip install` |
|---|---|
| Sans cache (CI #5, Merge PR #4) | 4 s |
| Avec cache – 1er passage (cache miss, le cache est créé – CI #7, Merge PR #5) | 4 s |
| Avec cache – 2e passage (cache hit – CI #7 relancé) | 2 s |

Analyse : au premier passage avec cache, la durée ne change pas (4 s) : le cache n'existe pas encore, pip télécharge tout puis le cache est sauvegardé en fin de job. Au second passage, le cache est restauré (`Cache restored from key...`) et `pip install` passe de 4 s à 2 s, soit environ 50 % de gain. Le gain absolu reste faible car le projet n'a que 8 dépendances légères ; il sera plus marqué quand les dépendances seront plus nombreuses ou plus lourdes.

![CI #7 relancé : 4 jobs verts, pip install en 2 s avec paquets en cache](docs/captures/07-ci-multi-jobs-cache.png)

- Industrialisation du pipeline (TP 1C) :
  - Job `Lint (ruff)` puis job `Tests` (`needs: lint`) en matrice Python 3.11 / 3.12 (`fail-fast: false` pour voir le résultat des deux versions).
  - Rapport JUnit archivé pour chaque version avec `actions/upload-artifact@v4` et `if: always()` (disponible même si les tests échouent).
  - Cache pip activé via `actions/setup-python@v5` (`cache: pip`, clé basée sur `requirements-dev.txt`).
  - Ruleset `main` : *Require status checks to pass* avec `Lint (ruff)`, `Tests (Python 3.11)`, `Tests (Python 3.12)` + *Require branches to be up to date before merging*.
  - Preuve qu'une PR avec un test cassé ne peut pas être fusionnée (capture) :
  - Badge CI ajouté en haut du README ; bloc `concurrency` (`cancel-in-progress: true`) pour annuler les exécutions obsolètes d'une même branche.
  - Intérêt de la matrice : vérifier que l'application fonctionne sur les deux versions de Python supportées, et détecter tôt une incompatibilité avant une montée de version.
  - Intérêt de `concurrency` : quand plusieurs commits sont poussés rapidement, seul le dernier est testé, ce qui économise des minutes de runner et évite d'attendre des résultats devenus inutiles.
  - Job `security` (`pip check`) conservé : il vérifie la cohérence des versions de dépendances installées, en parallèle des tests (il dépend aussi de `lint`).
- Difficultés rencontrées :
  - Les nouveaux noms de checks (`Tests (Python 3.11)`, `Tests (Python 3.12)`) n'étaient pas proposés dans le ruleset tant que le workflow modifié n'avait pas tourné au moins une fois : il a fallu ouvrir la PR et laisser le pipeline s'exécuter avant de configurer les status checks.
  - Le workflow ne se déclenche que sur un push vers `main` ou une pull request vers `main` : un simple push sur une branche de travail ne lance rien, il faut ouvrir la PR.
  - Comparer les durées demande de regarder le même job et la même étape d'un run à l'autre, en tenant compte du renommage des jobs (`Tests unitaires (Pytest)` devenu `Tests (Python 3.12)`).
  - Le cache est lié à la branche : un cache créé sur la branche d'une PR n'est pas réutilisable par `main`, d'où un premier passage sans gain sur `main`.


