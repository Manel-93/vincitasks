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

## Jour 2 – Conteneurisation et livraison continue (PR #7, `feat/conteneurisation`)

- **Dockerfile multi-stage** :
  - Étape `builder` : installe uniquement les dépendances de production (`requirements.txt`) dans un préfixe isolé `/install` avec `pip install --no-cache-dir --prefix=/install`.
  - Étape finale : ne récupère que `/install` et le code de l'application. Les outils de build et le cache pip restent dans l'étape `builder` et n'arrivent pas dans l'image livrée.
  - Exécution en **utilisateur non-root** (`appuser`, UID/GID 10001, shell `nologin`) : si l'application est compromise, l'attaquant n'a pas les droits root dans le conteneur.
  - `ARG APP_VERSION` transmis en variable d'environnement, pour que l'application connaisse la version qu'elle exécute.
  - Base SQLite dans `/tmp/vincitasks.db` (`VINCITASKS_DB`), seul répertoire accessible en écriture à l'utilisateur non-root.
  - `HEALTHCHECK` sur `/health` (toutes les 30 s) : Docker sait si l'application répond vraiment, pas seulement si le processus tourne.
  - Lancement en production avec `gunicorn` sur le port 8000, au lieu du serveur de développement Flask.
- **`.dockerignore`** : exclut `.git`, `.venv`, les caches (`__pycache__`, `.pytest_cache`), les tests et les bases locales (`*.db`, `*.sqlite3`). Le contexte de build est plus léger, et ni données locales ni historique Git ne se retrouvent dans l'image.
- **Comparaison des tailles d'image** :

| Image | Base | Taille |
|---|---|---|
| `vincitasks:local` | `python:3.12-slim` (multi-stage) | **200 MB** |
| `vincitasks:full` | `python:3.12` (image complète) | **1,64 GB** |

  Analyse : avec la base `slim`, l'image est environ **8 fois plus petite** (−88 %). L'image `python:3.12` complète embarque une Debian complète (compilateurs, en-têtes, outils système) dont l'application n'a pas besoin à l'exécution. Une image plus petite se télécharge et se déploie plus vite, coûte moins en stockage dans le registre, et réduit la surface d'attaque : moins de paquets, donc moins de vulnérabilités potentielles.

- **Workflow de livraison continue `cd.yml`** (publication sur GitHub Container Registry) :
  - Déclenché sur un push vers `main` et sur les tags `v*.*.*`.
  - Permissions minimales : `contents: read`, `packages: write`. Authentification avec le `GITHUB_TOKEN` du workflow, sans secret personnel à gérer.
  - `docker/metadata-action` génère les tags : `sha-<commit>` pour chaque commit sur `main`, et numéro de version sémantique (`1.2.3`) pour un tag `v1.2.3`. Chaque image est ainsi traçable jusqu'au commit qui l'a produite.
  - Build et push avec `docker/build-push-action` + Buildx, avec un cache de couches Docker dans GitHub Actions (`cache-from/cache-to: type=gha`) pour accélérer les builds suivants.
  - La version calculée est passée au build (`APP_VERSION`).
- Difficultés rencontrées :
  - L'utilisateur non-root ne peut pas écrire dans le répertoire de l'application : il a fallu déplacer la base SQLite dans `/tmp` et donner les droits avec `chown`.
  - Les dépendances installées avec `--prefix=/install` ne sont pas trouvées automatiquement : il a fallu compléter `PATH` et `PYTHONPATH` dans l'étape finale.

## TP 2B – Déploiement continu en recette et en production (`feat/deploiement-continu`)

### Environnements GitHub (étape 5)

| Environnement | Règles de protection | Branches autorisées |
|---|---|---|
| `recette` | Aucune : déploiement automatique dès que l'image est publiée | `main` et tags `v*` |
| `production` | **Required reviewers** : approbation obligatoire avant le déploiement (*Prevent self-review* activé en binôme) | `main` et tags `v*` |

Limiter les branches autorisées empêche qu'un workflow lancé depuis une branche de travail déploie en recette ou en production. Seul du code fusionné dans `main` (donc relu et testé par la CI) ou une version taguée peut être déployé.

### Scripts de déploiement (étape 6.1)

- `.gitattributes` (`*.sh text eol=lf`) : force les fins de ligne Unix pour les scripts. Sans ce fichier, Git sous Windows les extrait en CRLF, et `bash` échoue sur le runner Linux (`$'\r': command not found`).
- `scripts/deploy.sh <env> <image>` : supprime l'éventuel conteneur précédent `vincitasks-<env>`, puis lance la nouvelle image sur le port 8000.
- `scripts/smoke-test.sh <version>` : interroge `/health` jusqu'à 20 fois (toutes les 2 s, le temps que gunicorn démarre). Il réussit seulement si la version renvoyée est exactement celle attendue. Le test vérifie donc que l'application répond, mais aussi que **c'est bien la bonne version qui tourne**.
- Les scripts sont appelés avec `bash scripts/...`, car Git sous Windows ne conserve pas le droit d'exécution.
- Vérification locale : image construite avec `APP_VERSION=0.0.2-test`, `deploy.sh` puis `smoke-test.sh 0.0.2-test` → succès. Avec une version attendue erronée (`9.9.9`), le test échoue bien (`Version inattendue : {"status":"ok","version":"0.0.2-test"}`, code de sortie 1). `docker exec ... id` renvoie `uid=10001(appuser)`.

### Pipeline `cd.yml` (étapes 6.2 à 6.4)

```
image ──► deploy-recette ──► [approbation] ──► deploy-production
```

- **Job `image`** : il expose deux sorties.
  - `version` (`steps.meta.outputs.version`) : `sha-xxxxxxx` sur un push dans `main`, `1.2.3` sur un tag `v1.2.3`.
  - `image` : la référence immuable `ghcr.io/manel-93/vincitasks@sha256:...`, construite à partir de la sortie `digest` de `build-push-action`. Le nom est passé en minuscules (`${IMAGE_NAME,,}`) car GHCR refuse les majuscules (`Manel-93`).
- **Job `deploy-recette`** (`needs: image`, `environment: recette`) : connexion à GHCR, déploiement **par digest**, puis test de fumée sur la version attendue.
- **Job `deploy-production`** (`needs: [image, deploy-recette]`, `environment: production`) : il est mis en attente jusqu'à l'approbation. Il fait ensuite le même déploiement par digest et le même test de fumée, puis écrit un résumé dans `$GITHUB_STEP_SUMMARY` (image, version, commit, auteur).
- **Pourquoi déployer par digest et non par tag** : un tag (`1.0.0`, `sha-abc1234`) est une étiquette mobile, qu'on peut repousser sur une autre image. Le digest `sha256:` identifie le contenu exact de l'image. En déployant le digest produit par le job `image`, on garantit que la production reçoit exactement les octets testés en recette.
- **Permissions minimales** : `permissions: {}` au niveau du workflow, donc aucun droit par défaut. Ensuite, chaque job déclare uniquement ce dont il a besoin :

| Job | Permissions | Pourquoi |
|---|---|---|
| `image` | `contents: read`, `packages: write` | Lire le code et pousser l'image sur GHCR |
| `deploy-recette` | `contents: read`, `packages: read` | Récupérer les scripts et tirer l'image |
| `deploy-production` | `contents: read`, `packages: read` | Idem |

  L'authentification se fait avec le `GITHUB_TOKEN` éphémère du workflow. Aucun secret n'est écrit en clair.
- Corrections faites au passage sur le TP 2A :
  - `cd.yml` contenait encore les commandes shell qui avaient servi à le créer (`mkdir -p ...`, `cat << 'EOF' > ...`, `EOF`), ce qui le rendait invalide.
  - Le `Dockerfile` avait gardé `FROM python:3.12` (la variante utilisée pour la comparaison de taille) : il est repassé en `python:3.12-slim`, ce qui donne bien une image de 200 MB.

### Déroulé complet (étape 7)

Après fusion de la PR : `image` → `deploy-recette` (automatique) → `deploy-production`, en attente de l'approbation du reviewer, puis exécution.

- Écran d'attente d'approbation :

<!-- TODO : ajouter la capture docs/captures/09-attente-approbation.png -->

- Résumé de déploiement en production :

<!-- TODO : ajouter la capture docs/captures/10-resume-deploiement.png -->

- Difficultés rencontrées :
  - Le job `deploy-production` attend une approbation humaine. Tant qu'elle n'est pas donnée, le run reste « Waiting ». C'est voulu : c'est le contrôle des changements avant la production.
  - Le test de fumée doit tolérer le temps de démarrage du conteneur. Les premières requêtes échouent (`Empty reply from server`) avant que gunicorn écoute, d'où la boucle de 20 tentatives.


