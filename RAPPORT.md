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

### Première version `v1.0.0` (étape 4)

- Tag `v1.0.0` posé sur `main` (commit `a10d7d9`) et poussé : le workflow CD a publié l'image avec les tags `1.0.0` et `sha-a10d7d9`.
- Digest de l'image `1.0.0` :

```
ghcr.io/manel-93/vincitasks@sha256:f7c95d0a20b7fc0fe12b8a7a1b0a7a9a68221d44684ebd0fc259488508a98af5
```

- **Tag ou digest** : un tag (`1.0.0`, `latest`) est une étiquette lisible et **mobile**, qu'on peut à tout moment repousser vers une autre image. Le digest `sha256:` est l'empreinte cryptographique du contenu de l'image. Il est donc **immuable** et garantit qu'on déploie exactement les octets construits et testés.
- Remarque : l'image `1.0.0` pèse 1,64 GB, car elle a été construite avant que le `Dockerfile` soit repassé en `python:3.12-slim` (correction faite dans la PR #11). Les images suivantes font 200 MB.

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

## TP 2C – Release versionnée et retour arrière (`feat/release-rollback`)

### Release automatique (étape 8)

Un job `release` a été ajouté à `cd.yml` :

- `needs: deploy-production` : une release n'est créée que pour une version **réellement déployée et validée en production**.
- `if: startsWith(github.ref, 'refs/tags/v')` : le job ne tourne que sur un tag de version, jamais sur un simple push dans `main`.
- Seule permission : `contents: write`, nécessaire pour créer la release. Le job n'a aucun accès aux packages.
- La commande `gh release create "$GITHUB_REF_NAME" --generate-notes --verify-tag` génère les notes de version à partir des PR fusionnées depuis le tag précédent. `--verify-tag` fait échouer la commande si le tag n'existe pas sur le dépôt.
- `GH_REPO` est fourni au job : sans `checkout`, la CLI `gh` ne peut pas deviner le dépôt.

**Pourquoi `v1.1.0` est un incrément mineur** : selon le versionnement sémantique (MAJEUR.MINEUR.CORRECTIF), on incrémente le MINEUR quand on ajoute une fonctionnalité **compatible avec l'existant**. Le champ `priorite` est une nouveauté de ce type. Il est optionnel à la création d'une tâche (valeur par défaut `normale`, colonne `DEFAULT 'normale'` en base), donc un client qui appelle `POST /tasks` avec seulement `title` fonctionne exactement comme avant. Les réponses gagnent un champ, sans qu'aucun champ ne soit retiré ou renommé. Ce n'est pas un correctif (qui donnerait `1.0.1`), car on ajoute une fonctionnalité. Ce n'est pas non plus une version majeure (`2.0.0`), car rien ne casse pour les clients existants.

Publication :

```bash
git switch main && git pull
git tag -a v1.1.0 -m "Champ priorité, déploiement continu et release automatique"
git push origin v1.1.0
```

- Résultat : le push du tag `v1.1.0` (commit `9f80a2f`) a déclenché le run **CD #14**, terminé en **Success** en 1 min 30 s. Les 4 jobs se sont enchaînés : `image` (42 s) → `deploy-recette` (12 s) → `deploy-production` (19 s, après approbation) → `release` (4 s). Le job `release`, qui ne tourne que sur les tags, a bien été exécuté. Sur le run de fusion de la PR #12 dans `main` (CD #13), il avait été ignoré, comme prévu. Le workflow **Rollback production** apparaît aussi dans la liste des workflows depuis la fusion de `rollback.yml` dans `main`.

![Liste des runs : CD #14 sur le tag v1.1.0 en succès, workflow Rollback production disponible](docs/captures/11-actions-runs-v1.1.0.png)

![CD #14 sur v1.1.0 : image, deploy-recette, deploy-production puis release, tous verts](docs/captures/12-cd-v1.1.0-release.png)

### Workflow de retour arrière `rollback.yml` (étape 9)

- Déclenché manuellement (`workflow_dispatch`), avec une entrée **obligatoire** `version` (format `1.0.0`, sans `v`).
- `environment: production` : le retour arrière passe par la **même approbation** qu'un déploiement normal. On ne contourne pas le contrôle des changements, même en urgence.
- Permissions minimales : `contents: read` (scripts) et `packages: read` (tirer l'image). Aucun droit par défaut (`permissions: {}`).
- **Échec explicite** si la version n'existe pas : `docker pull ghcr.io/manel-93/vincitasks:<version>`. En cas d'échec, une annotation `::error::` « Image introuvable » apparaît et le job s'arrête avant de toucher la production.
- Une fois l'image tirée, le tag est converti en **référence par digest** (`RepoDigests`), puis la production est redéployée **par digest** avec `scripts/deploy.sh`, comme dans `cd.yml`.
- Le test de fumée vérifie que `/health` renvoie bien la version demandée.
- Un résumé (version, image, auteur, heure de début et heure du test de fumée réussi) est écrit dans `$GITHUB_STEP_SUMMARY`, ce qui aide à mesurer le temps de restauration.
- `concurrency: rollback-production` : deux retours arrière ne peuvent pas s'exécuter en même temps.
- Vérification locale du scénario : `docker pull ghcr.io/manel-93/vincitasks:1.0.0`, puis `deploy.sh` par digest et `smoke-test.sh 1.0.0` → succès. `docker pull ...:9.9.9` échoue avec `not found`, ce qui déclenche l'échec explicite.

### Exercice d'incident (étape 10)

Scénario : la `1.1.0` est déclarée défectueuse par le support, retour à la `1.0.0`.

Heures en heure de Paris (UTC+1). Le résumé du workflow les affiche en UTC.

| Étape | Heure | Source |
|---|---|---|
| Décision de revenir à la 1.0.0 | ≈ 16:17:25 | Lancement immédiat après la décision |
| Lancement de *Rollback production* avec `1.0.0` | ≈ 16:17:25 | Début du run (durée totale 55 s) |
| Approbation donnée, début du déploiement | 16:18:09 | Résumé du run (15:18:09 UTC) |
| Test de fumée réussi (`/health` renvoie `1.0.0`) | 16:18:17 | Résumé du run (15:18:17 UTC) |
| **Temps de restauration (décision → test de fumée réussi)** | **≈ 55 s** | |

Décomposition :
- **≈ 44 s d'attente d'approbation** (lancement → approbation), soit **80 % du temps total** ;
- **8 s de déploiement technique** (pull de l'image par tag, conversion en digest, `docker run`, test de fumée).

Le run déploie bien l'image `ghcr.io/manel-93/vincitasks@sha256:f7c95d0a20b7fc0fe12b8a7a1b0a7a9a68221d44684ebd0fc259488508a98af5`, c'est-à-dire **exactement le digest de la 1.0.0** relevé au TP 2A. La production est revenue à la version prévue, octet pour octet.

**Limite de la mesure** : ici, la décision, le lancement et l'approbation ont été faits par la même personne, au même poste, en connaissant le scénario à l'avance. Dans un incident réel, il faudrait ajouter le temps de détection, celui de la décision (qui décide, sur quelle version revenir) et le délai pour joindre un approbateur. C'est ce temps humain, et non le déploiement, qui domine le temps de restauration.

![Rollback production #1 : succès en 55 s, job rollback en 28 s](docs/captures/13-rollback-run.png)

![Résumé du rollback : image 1.0.0 par digest, déploiement à 15:18:09 UTC, test de fumée réussi à 15:18:17 UTC](docs/captures/13-rollback-resume.png)

**Idées pour réduire le temps de restauration :**

1. **Ne pas reconstruire ni retélécharger au moment de l'incident.** Toutes les versions sont déjà publiées sur GHCR. Garder l'image précédente en cache sur la cible, ou mieux, garder l'ancienne version prête à côté de la nouvelle (déploiement **blue/green**), réduit le retour arrière à une bascule de trafic de quelques secondes, au lieu d'un `docker pull` puis d'un démarrage.
2. **Réduire l'attente humaine, qui est le poste le plus long.** Désigner plusieurs approbateurs d'astreinte dans l'environnement `production` (le premier disponible valide), et préparer une procédure d'incident écrite (qui décide, quelle version viser), pour lancer le workflow immédiatement après la décision.
3. Bonus : **automatiser la détection et le retour arrière.** Si le test de fumée post-déploiement échoue en production, le pipeline peut relancer automatiquement la version précédente (récupérée depuis la dernière release). Le temps entre la panne et la restauration ne dépend alors plus d'un signalement du support.


## Jour 3 – Sécuriser le pipeline (shift left)

### TP 3A · Étape 1 – Inventaire des secrets

#### Gitleaks (`gitleaks git -v`, version 8.30.1, historique complet : 17 commits analysés)

Résultat : **1 fuite détectée** (`leaks found: 1`).

| Fichier et ligne | Règle gitleaks | Vrai secret ou faux positif ? | Justification |
|---|---|---|---|
| `app/config.py:10` (commit `0c5e1e1`, « import du code de départ ») | `generic-api-key` | **Vrai secret** | La valeur `u7Kp2Q…Ka9Pq` est une chaîne aléatoire de 40 caractères (entropie 5,13), affectée à `STORAGE_SECRET_ACCESS_KEY`. C'est la clé secrète d'accès au stockage, au format des clés AWS. Ce n'est ni une valeur d'exemple, ni une donnée de test : elle est chargée par la configuration de l'application. Elle est présente dans le code actuel **et** dans l'historique Git (depuis le premier commit), donc publique sur GitHub. Elle doit être considérée comme compromise et révoquée. |

Empreinte gitleaks (pour le futur `.gitleaksignore`, après révocation) :
`0c5e1e1860a3b1656500ce2e89211b4e0ffd81d6:app/config.py:generic-api-key:10`

Secrets présents dans `app/config.py` mais **non détectés** par gitleaks :

| Ligne | Valeur | Pourquoi gitleaks ne la voit pas |
|---|---|---|
| `app/config.py:8` | `SECRET_KEY = "vinci-super-secret-key-2026"` | Chaîne lisible, à faible entropie : elle ne correspond à aucun motif connu et passe sous le seuil d'entropie de `generic-api-key`. C'est pourtant un **vrai secret** : la clé Flask qui signe les sessions. Quiconque la connaît peut forger un cookie de session. |
| `app/config.py:9` | `STORAGE_ACCESS_KEY_ID = "AKIAZ7…0001"` (masqué ici) | Avec gitleaks **8.30.1**, la règle `aws-access-token` attend `AKIA` suivi de 16 caractères en base32 (`A-Z`, `2-7`). Or `0` et `1` ne font pas partie de cet alphabet, donc le motif ne correspond pas. En revanche, gitleaks **8.21.2** (la version du hook pre-commit) utilise une règle plus large (`A-Z0-9`) et **le détecte** : la détection dépend de la version de l'outil. C'est un identifiant de clé (non secret à lui seul), mais associé à la clé secrète de la ligne 10, il donne un accès complet au stockage. |

**Conclusion** : un outil de détection de secrets ne voit que ce qui ressemble à un secret. Un scan sans alerte ne prouve pas l'absence de secret, d'où l'intérêt de combiner plusieurs outils et la revue de code.

#### Bandit (`bandit -r app wsgi.py`) – alertes B105 (`hardcoded_password_string`)

| Fichier et ligne | Variable concernée | Valeur signalée | Sévérité / confiance |
|---|---|---|---|
| `app/config.py:8` | `SECRET_KEY` | `'vinci-super-secret-key-2026'` | Low / Medium |
| `app/config.py:10` | `STORAGE_SECRET_ACCESS_KEY` | `'u7Kp2Q…Ka9Pq'` | Low / Medium |

Le même scan Bandit remonte aussi 3 alertes de sévérité **moyenne**, qui ne sont pas des secrets mais seront traitées au TP 3C :

| Règle | Fichier et ligne | Problème |
|---|---|---|
| B104 `hardcoded_bind_all_interfaces` | `wsgi.py:6` | `app.run(host="0.0.0.0", ..., debug=True)` : écoute sur toutes les interfaces, avec le mode debug activé |
| B608 `hardcoded_sql_expressions` | `app/routes.py:74` | Requête SQL construite par concaténation de `q` : injection SQL |
| B506 `yaml_load` | `app/routes.py:82` | `yaml.load(..., Loader=yaml.Loader)` : désérialisation non sûre, exécution de code possible |

#### Gitleaks et Bandit trouvent-ils les mêmes choses ?

**Non.** Les deux outils se recoupent sur un seul point : la clé `STORAGE_SECRET_ACCESS_KEY` (ligne 10). Pour le reste, chacun voit ce que l'autre ne voit pas :

| | Gitleaks | Bandit |
|---|---|---|
| `SECRET_KEY` (l. 8) | Non détecté | **B105** |
| `STORAGE_ACCESS_KEY_ID` (l. 9) | Non détecté en 8.30.1 (détecté par 8.21.2) | Non détecté (le nom ne contient pas `password`, `secret`, `token`…) |
| `STORAGE_SECRET_ACCESS_KEY` (l. 10) | **generic-api-key** | **B105** |
| Injection SQL, YAML, debug | Hors périmètre | B608, B506, B104 |

**Pourquoi** : ils ne cherchent pas la même chose, ni au même endroit.
- **Gitleaks** analyse **tout l'historique Git** (chaque commit, chaque branche, y compris les fichiers supprimés depuis) et **tous les types de fichiers**. Il s'appuie sur la **valeur** : des motifs de formats connus (clés AWS, jetons GitHub `ghp_`, clés privées…) et l'entropie de la chaîne. Il ignore le langage et le nom de la variable. Il rate donc un secret « lisible » comme `vinci-super-secret-key-2026`, mais il trouverait un secret effacé du code depuis longtemps.
- **Bandit** analyse uniquement le **code Python actuel** (`app/` et `wsgi.py`), sans l'historique. Il s'appuie sur le **nom** : il signale une chaîne en dur affectée à une variable dont le nom évoque un mot de passe (`SECRET`, `PASSWORD`, `TOKEN`…), quelle que soit la valeur. Il rate donc `STORAGE_ACCESS_KEY_ID`, et ne verrait pas un secret supprimé du code mais resté dans l'historique. En revanche, c'est un outil de **SAST** : il détecte aussi des mauvaises pratiques de code (injection SQL, désérialisation, debug), qui ne relèvent pas des secrets.

Les deux outils sont donc **complémentaires** : gitleaks protège l'historique et tout le dépôt, Bandit la qualité de sécurité du code Python. Aucun des deux ne suffit seul.

### TP 3A · Étape 2 – Procédure de remédiation (si les secrets étaient réels)

**Principe** : un secret poussé sur un dépôt GitHub doit être considéré comme **compromis dès la première seconde**. Des robots parcourent en continu les pushs publics à la recherche de clés. Le supprimer du code ne le rend pas secret à nouveau : la seule action qui neutralise le risque, c'est la **révocation**. La PSSI (R1) impose de le faire sous 24 heures.

**Ordre des actions :**

1. **Révoquer immédiatement**, avant toute modification du code :
   - désactiver puis supprimer la clé `STORAGE_ACCESS_KEY_ID` / `STORAGE_SECRET_ACCESS_KEY` dans la console du fournisseur de stockage ;
   - générer une nouvelle `SECRET_KEY` Flask. Changer cette clé invalide toutes les sessions existantes, y compris d'éventuels cookies forgés.
2. **Générer de nouveaux secrets** et les stocker uniquement dans le gestionnaire de secrets (secrets d'environnement GitHub `production`). Jamais dans le code, un fichier `.env` commité ou un ticket.
3. **Redéployer** l'application avec les nouveaux secrets, puis vérifier qu'elle fonctionne (test de fumée). On ne révoque pas l'ancienne clé de stockage avant que la nouvelle soit en place si cela coupe le service. On le fait dans la foulée, dans la même intervention.
4. **Retirer les secrets du code** : variables d'environnement (étape 3), revue de la PR, fusion.
5. **Prévenir** :
   - le **RSSI**, qui pilote l'incident et décide d'une éventuelle déclaration (CNIL sous 72 h si des données personnelles ont pu être lues) ;
   - le **responsable de l'application** et l'**équipe** (pour qu'ils ne réutilisent pas l'ancienne clé) ;
   - le **propriétaire du compte de stockage** ou l'équipe infra, qui a accès aux journaux.
6. **Vérifier qu'aucun usage frauduleux n'a eu lieu**, sur la période allant du premier commit contenant le secret (`0c5e1e1`, 15/12/2026) jusqu'à la révocation :
   - consulter les journaux d'accès du fournisseur (CloudTrail ou équivalent) pour l'identifiant de clé `STORAGE_ACCESS_KEY_ID` : adresses IP inconnues, heures inhabituelles, listage ou téléchargement massif d'objets, création de ressources ;
   - vérifier la facturation (hausse anormale = minage, exfiltration) ;
   - pour `SECRET_KEY`, rechercher dans les journaux applicatifs des sessions ouvertes sans connexion préalable ;
   - consulter l'onglet **Security › Secret scanning** de GitHub, qui indique si le secret a été détecté publiquement.
7. **Tracer et prévenir la récidive** : fiche d'incident (chronologie, impact, actions), ajout de l'empreinte dans `.gitleaksignore` avec la date de révocation, contrôles automatiques (gitleaks en pre-commit et en CI, push protection).

**Faut-il réécrire l'historique Git ?** (`git filter-repo` ou BFG, puis `git push --force`)

| | |
|---|---|
| **Avantages** | Le secret disparaît de l'historique visible du dépôt et des futurs clones. Les scanners (gitleaks en CI) ne remontent plus d'alerte sans fichier d'exception. Le dépôt redevient conforme à la lettre de la règle R1 (« ni dans l'historique »). |
| **Risques** | Tous les SHA de commits changent : les branches, PR ouvertes, tags (`v1.0.0`, `v1.1.0`) et références (images `sha-xxxxxxx`, notes de release) ne correspondent plus. Chaque développeur doit re-cloner, et un clone ancien qui repousse réintroduit le secret. Il faut lever temporairement la protection `Block force pushes` de `main`, ce qui affaiblit le contrôle des changements. |
| **Ce que ça ne résout pas** | Le secret a **déjà été exposé** : il peut exister dans des forks, des clones locaux, les caches et l'API de GitHub (les anciens commits restent accessibles par leur SHA tant que le support GitHub ne les purge pas), ou chez un attaquant qui l'a récupéré. Réécrire l'historique **ne remplace jamais la révocation**. |

**Décision** : on **révoque** et on **ne réécrit pas** l'historique. Une fois le secret révoqué, sa présence dans l'historique ne présente plus de risque. On documente l'exception dans `.gitleaksignore` (empreinte + date de révocation). Une réécriture ne se justifierait que si l'on ne pouvait pas révoquer le secret (donnée sensible et non une clé, par exemple), et encore, avec une demande de purge au support GitHub.

### TP 3A · Étape 3 – Externaliser les secrets

- `app/config.py` : les trois valeurs en dur sont remplacées par `os.environ.get("NOM", "")` (`SECRET_KEY`, `STORAGE_ACCESS_KEY_ID`, `STORAGE_SECRET_ACCESS_KEY`).
- Secret d'environnement `SECRET_KEY` ajouté dans **Settings › Environments › production › Add secret**. Il n'est lisible que par les jobs qui s'exécutent dans l'environnement `production`, donc après approbation.
- `scripts/deploy.sh` passe la variable au conteneur avec `-e SECRET_KEY`. Avec cette syntaxe, Docker reprend la valeur de l'environnement du job : le secret n'apparaît jamais en clair dans la ligne de commande ni dans les journaux.
- Dans `cd.yml` (job `deploy-production`) et `rollback.yml`, la valeur est fournie par `env: SECRET_KEY: ${{ secrets.SECRET_KEY }}` sur l'étape de déploiement. GitHub masque automatiquement sa valeur (`***`) dans les logs.
- Les tests passent toujours : `pytest` → **9 passed**.

### TP 3A · Étape 4 – gitleaks en CI et en pre-commit

- `.github/workflows/security.yml`, job `secrets` (`Secrets (gitleaks)`) : `actions/checkout` avec `fetch-depth: 0` (historique complet), puis `gitleaks/gitleaks-action`. Déclenché sur les PR et les pushs sur `main`.
- **Le job échoue-t-il alors que les secrets ont été retirés ? Oui.** Retirer les secrets de `config.py` ne modifie que le **dernier** commit. Avec `fetch-depth: 0`, gitleaks analyse **tout l'historique**, et le commit `0c5e1e1` contient toujours la clé `STORAGE_SECRET_ACCESS_KEY`. C'est exactement le comportement voulu : un secret qui a été poussé une fois reste exposé, même s'il n'est plus dans le code.
- **Résultat en CI** : une fois le `.gitleaksignore` ajouté, le job **Secrets (gitleaks)** passe au vert sur la PR #13 (8 s). Il analyse bien tout l'historique, mais ignore uniquement les deux occurrences révoquées.

![Workflow Security #2 sur la PR #13 : job Secrets (gitleaks) en succès](docs/captures/17-security-gitleaks-pr13.png)
- **`.gitleaksignore`** : il contient l'empreinte `0c5e1e1860a3b1656500ce2e89211b4e0ffd81d6:app/config.py:generic-api-key:10`, commentée avec la date de révocation (2026-12-17). L'empreinte inclut le SHA du commit : seule **cette** occurrence est ignorée. Si la même clé ou une autre réapparaît dans un nouveau commit, gitleaks la signalera à nouveau. Après ajout, `gitleaks git` → `no leaks found`.
- **`.pre-commit-config.yaml`** avec le hook `gitleaks` (`rev: v8.21.2`), activé par `pre-commit install`. Il analyse les fichiers indexés **avant** la création du commit : le secret ne quitte jamais le poste du développeur (shift left).
- Test avec un faux jeton GitHub (`ghp_` suivi de 36 caractères) : le hook est en échec (`Detect hardcoded secrets ... Failed`, règle `github-pat`) et le commit est refusé.

![Commit refusé par le hook pre-commit gitleaks : faux jeton ghp_ détecté (règle github-pat)](docs/captures/14-precommit-gitleaks-refus.png)

- **Limite constatée : contournement par l'encodage.** Lors d'un premier essai, le faux jeton a été écrit depuis Windows PowerShell 5.1 avec `echo '...' > faux.py`. PowerShell produit alors un fichier **UTF-16**, que Git enregistre comme **binaire** (`faux.py | Bin`). Le hook a affiché `Detect hardcoded secrets....Passed` et **le commit a été accepté**, car gitleaks n'analyse pas les fichiers binaires. Le commit, resté local, a été annulé (`git reset --soft HEAD~1`). Le test a ensuite été refait avec un fichier en ASCII (`Set-Content -Encoding ascii`) : cette fois, le commit a été refusé (capture ci-dessus).
  Conséquence : le hook pre-commit est une **première barrière**, mais pas une garantie. Il peut aussi être désactivé (`git commit --no-verify`) ou simplement pas installé. Il doit donc être complété par des contrôles **côté serveur**, que le développeur ne peut pas contourner : *Push protection* de GitHub et job gitleaks obligatoire en CI.

![Hook pre-commit contourné : fichier UTF-16 vu comme binaire, commit accepté](docs/captures/14b-precommit-contourne-utf16.png)

- **Settings › Code security** : *Secret Protection* (secret scanning) et *Push protection* activés. GitHub analyse les pushs côté serveur et bloque un push contenant un secret connu, même si le développeur n'a pas installé pre-commit.

![Settings › Code security : Secret Protection activée et Push protection sur On](docs/captures/15-secret-scanning-push-protection.png)

### TP 3A · Étape 5 – Durcir les workflows

Appliqué à **tous** les workflows (`ci.yml`, `cd.yml`, `rollback.yml`, `security.yml`) :

- **`permissions: {}` au niveau du workflow**, puis droits déclarés job par job :

| Workflow | Job | Permissions |
|---|---|---|
| `ci.yml` | `lint`, `test`, `security` | `contents: read` |
| `cd.yml` | `image` | `contents: read`, `packages: write` |
| `cd.yml` | `deploy-recette`, `deploy-production` | `contents: read`, `packages: read` |
| `cd.yml` | `release` | `contents: write` |
| `rollback.yml` | `rollback` | `contents: read`, `packages: read` |
| `security.yml` | `secrets` | `contents: read` |

  Auparavant, `ci.yml` déclarait `contents: read` au niveau du workflow, dont héritaient tous les jobs. Désormais, un job ajouté plus tard n'a **aucun droit** tant qu'on ne lui en donne pas explicitement.
- **`persist-credentials: false`** sur tous les `actions/checkout`. Par défaut, checkout laisse le jeton dans `.git/config`, où n'importe quelle étape suivante (y compris une dépendance compromise lancée par `pip install`) pourrait le lire. Aucun de nos jobs ne pousse de commit, donc le jeton n'a pas à rester sur le disque.
- **Épinglage par SHA de commit complet**, version en commentaire, pour **toutes** les actions (pas seulement checkout et setup-python) :

| Action | SHA épinglé | Version |
|---|---|---|
| `actions/checkout` | `11d5960a326750d5838078e36cf38b85af677262` | v4.4.0 |
| `actions/setup-python` | `a26af69be951a213d495a4c3e4e4022e16d87065` | v5.6.0 |
| `actions/upload-artifact` | `ea165f8d65b6e75b540449e92b4886f43607fa02` | v4.6.2 |
| `docker/setup-buildx-action` | `8d2750c68a42422c14e847fe6c8ac0403b4cbd6f` | v3.12.0 |
| `docker/login-action` | `c94ce9fb468520275223c153574b00df6fe4bcc9` | v3.7.0 |
| `docker/metadata-action` | `c299e40c65443455700f0fdfc63efafe5b349051` | v5.10.0 |
| `docker/build-push-action` | `10e90e3645eae34f1e60eeb005ba3a3d33f178e8` | v6.19.2 |
| `gitleaks/gitleaks-action` | `dcedce43c6f43de0b836d1fe38946645c9c638dc` | v2 |

  Un tag comme `@v4` peut être déplacé par le mainteneur, ou par un attaquant qui compromet son compte, comme lors de l'attaque `tj-actions/changed-files` en 2025. Un SHA désigne un code précis et immuable. Dependabot (étape 6) proposera les mises à jour de ces SHA.
- **Aucune expression `${{ github.event... }}` dans un `run:`**. J'ai aussi déplacé dans des variables `env:` les autres expressions qui étaient injectées directement dans les commandes : `needs.image.outputs.*` dans `cd.yml`, et `inputs.version` / `steps.pull.outputs.image` dans `rollback.yml`. Une expression `${{ }}` est remplacée **dans le texte du script avant son exécution** : une valeur contenant `"; curl ... | sh` serait exécutée. Passée par `env:`, elle reste une simple donnée. Seule reste `${{ matrix.python-version }}` dans `ci.yml`, une constante définie dans le workflow lui-même.
- **Validation** : après fusion de la PR #13, le run **CD #15** s'est déroulé normalement avec les workflows durcis (actions épinglées par SHA, `permissions: {}`, `persist-credentials: false`, variables passées par `env:`) : `image` (22 s) → `deploy-recette` (19 s) → `deploy-production` (11 s, après approbation, avec le secret `SECRET_KEY`). `release` est ignoré, car ce n'est pas un tag. Le durcissement n'a rien cassé.

![Liste des runs CD : CD #15 (fusion de la PR #13) en succès](docs/captures/18-cd-runs-apres-tp3a.png)

![CD #15 : image, deploy-recette, deploy-production en succès, release ignoré (pas de tag)](docs/captures/19-cd-15-workflows-durcis.png)

### TP 3A · Étape 6 – Dependabot

`.github/dependabot.yml` surveille, chaque semaine :

- `pip` : `requirements.txt` et `requirements-dev.txt` ;
- `github-actions` : les actions des workflows (y compris la mise à jour des SHA épinglés à l'étape 5) ;
- `docker` : l'image de base `python:3.12-slim` du `Dockerfile`.

PR ouvertes par Dependabot (non fusionnées à ce stade) :

<!-- TODO : lister les PR Dependabot ouvertes + capture docs/captures/16-dependabot-pr.png -->

## TP 3B – Pipeline de sécurité (`feat/pipeline-securite`)

### Étape 7 – `security.yml` complet

**Déclencheurs** : push sur `main`, pull request vers `main`, `schedule` hebdomadaire (`cron: "0 6 * * 1"`, chaque lundi à 6 h UTC) et `workflow_dispatch` (lancement manuel). Le déclenchement planifié est important : une nouvelle CVE peut être publiée sur une dépendance **sans que le code change**. Sans scan régulier, on ne la verrait qu'au prochain commit.

Les 5 jobs tournent **en parallèle** (aucun `needs`) : un problème de dépendance n'empêche pas de voir les problèmes de code, et le pipeline reste rapide.

| Job | Outil | Ce qu'il analyse | Configuration | Bloquant ? | Permissions |
|---|---|---|---|---|---|
| `secrets` | gitleaks | Tout l'historique Git | `fetch-depth: 0` | **Oui** | `contents: read` |
| `sast` | Semgrep (conteneur `semgrep/semgrep`) | Code source | `--config p/python --config p/owasp-top-ten --sarif`, puis `upload-sarif` vers Code scanning | Non (rapport) | `contents: read`, `security-events: write` |
| `bandit` | Bandit | Code Python (`app`, `wsgi.py`) | `--severity-level medium` | **Oui** | `contents: read` |
| `sca` | pip-audit + Trivy | Dépendances (`requirements.txt`) | Trivy `fs`, `HIGH,CRITICAL`, `ignore-unfixed: true`, `exit-code: "1"` | **Oui** | `contents: read` |
| `image` | Trivy + SBOM | Image Docker construite (Debian + Python + dépendances) | Mêmes seuils, SBOM CycloneDX archivé 90 jours | **Oui** | `contents: read` |

Choix de configuration :
- **Semgrep non bloquant** : sans l'option `--error`, `semgrep scan` renvoie toujours 0. Ses résultats sont envoyés au format **SARIF** dans **Security › Code scanning**, où chaque alerte est suivie (ouverte, corrigée, ignorée avec justification). `upload-sarif` est exécuté avec `if: always()`. Seul ce job reçoit `security-events: write`.
- **Bandit `--severity-level medium`** : il applique la règle **R4** de la PSSI (« anomalies de sévérité moyenne ou supérieure bloquantes »). Les alertes B105 (sévérité *Low*) sont affichées sans bloquer.
- **`ignore-unfixed: true`** : seules les vulnérabilités **qui ont un correctif** font échouer le job, ce qui correspond à la règle **R3** (« vulnérabilité haute ou critique *disposant d'un correctif* »). Bloquer sur une faille sans correctif empêcherait toute livraison, sans action possible de l'équipe.
- **Scan de l'image en plus du scan des dépendances** : le scan `fs` ne voit que `requirements.txt`. Le scan `image` voit aussi les paquets du système (Debian de `python:3.12-slim`) et l'interpréteur Python réellement livrés (règle **R5**).
- **SBOM généré avant le scan bloquant** : l'inventaire CycloneDX est archivé (`upload-artifact`, `retention-days: 90`) même si le scan échoue ensuite. La preuve de la règle **R6** existe pour chaque build, et la durée de 90 jours répond à la règle **R10**.
- Toutes les actions sont épinglées par SHA : `github/codeql-action/upload-sarif` (v3.39.7) et `aquasecurity/trivy-action` (v0.36.0) s'ajoutent à la liste du TP 3A.

### Étape 8 – Contrôles obligatoires et problèmes détectés

Status checks ajoutés au ruleset `main` : `Secrets (gitleaks)`, `Bandit`, `SCA (pip-audit + Trivy)` et `Image (Trivy + SBOM)`. Le job `SAST (Semgrep)` n'est pas requis, car c'est un rapport.

<!-- TODO : capture du ruleset avec les nouveaux status checks → docs/captures/20-ruleset-checks-securite.png -->

Lancé sur le code actuel, le workflow **échoue**, comme attendu :

Run **Security #16** sur la PR #26 (commit `58e9679`) : **Failure** en 47 s.

| Job | Résultat | Étape en échec |
|---|---|---|
| Secrets (gitleaks) | ✅ | – (les secrets révoqués sont couverts par `.gitleaksignore`) |
| SAST (Semgrep) | ✅ | – (job de rapport, non bloquant par conception) |
| Bandit | ❌ | `Bandit scan` |
| SCA (pip-audit + Trivy) | ❌ | `pip-audit` (l'étape Trivy `fs` est passée) |
| Image (Trivy + SBOM) | ❌ | `Trivy image scan` (le SBOM a été généré et archivé avant) |

![Run Security #16 sur la PR #26 : Bandit, SCA et Image en échec, Secrets et SAST en succès](docs/captures/21-security-echec.png)

**Constat sur le job SCA** : c'est **pip-audit** qui bloque. Trivy `fs`, réglé sur `HIGH,CRITICAL` avec `ignore-unfixed`, n'a rien trouvé de bloquant dans `requirements.txt`, car la plupart des 14 vulnérabilités sont de sévérité moyenne. pip-audit, lui, échoue dès qu'une vulnérabilité est connue, quelle que soit sa sévérité. Les deux outils n'appliquent donc pas le même seuil : pip-audit est plus strict que la règle R3, ce qui va dans le sens de la sécurité, mais pourrait bloquer pour une vulnérabilité faible.

**Avertissements relevés dans le run** (non bloquants) :
- *CodeQL Action v3 will be deprecated in December 2026* : `github/codeql-action/upload-sarif` doit passer en **v4** ;
- plusieurs actions épinglées (`checkout`, `setup-python`, `upload-artifact`, `gitleaks-action`, `upload-sarif`) ciblent **Node.js 20**, désormais déprécié, et sont forcées en Node 24. Les mises à jour proposées par Dependabot (écosystème `github-actions`) régleront ce point.

#### Bandit (`--severity-level medium`) – 3 problèmes bloquants

| Outil | Règle | Fichier | Sévérité / confiance | Problème |
|---|---|---|---|---|
| Bandit | B104 `hardcoded_bind_all_interfaces` (CWE-605) | `wsgi.py:6` | Medium / Medium | `app.run(host="0.0.0.0", port=8000, debug=True)` : serveur de développement exposé sur toutes les interfaces, avec le **débogueur Werkzeug** actif, qui permet d'exécuter du code à distance |
| Bandit | B608 `hardcoded_sql_expressions` (CWE-89) | `app/routes.py:74` | Medium / Low | Requête construite par concaténation : `"... LIKE '%" + q + "%'"`, donc **injection SQL** via `?q=` |
| Bandit | B506 `yaml_load` (CWE-20) | `app/routes.py:82` | Medium / High | `yaml.load(..., Loader=yaml.Loader)` : **désérialisation non sûre**. Un document `!!python/object/apply:os.system` exécute une commande sur le serveur |

Les deux alertes B105 (`app/config.py`) ont disparu, puisque les secrets ont été externalisés au TP 3A.

#### pip-audit (`requirements.txt`) – 14 vulnérabilités dans 4 paquets

| Paquet | Version | Identifiant | CVE | Corrigé en | Résumé |
|---|---|---|---|---|---|
| Flask | 3.0.3 | PYSEC-2026-2151 | CVE-2026-27205 | 3.1.3 | En-tête `Vary: Cookie` absent lors de l'accès à la session : risque de mise en cache d'une réponse personnelle |
| Werkzeug | 3.0.3 | PYSEC-2026-1860 / PYSEC-2026-3417 | CVE-2024-49767 | 3.0.6 | Épuisement des ressources lors de l'analyse de `multipart/form-data` (déni de service) |
| Werkzeug | 3.0.3 | PYSEC-2026-2045 | CVE-2024-49766 | 3.0.6 | `safe_join` contournable avec des chemins UNC (Windows, Python < 3.11) |
| Werkzeug | 3.0.3 | PYSEC-2026-2046 | CVE-2025-66221 | 3.1.4 | `safe_join` accepte des noms de périphériques Windows |
| Werkzeug | 3.0.3 | PYSEC-2026-2044 | CVE-2026-21860 | 3.1.5 | Idem, variante avec extension |
| Werkzeug | 3.0.3 | PYSEC-2026-2320 | CVE-2026-27199 | 3.1.6 | Idem, variante précédée d'un chemin |
| Werkzeug | 3.0.3 | PYSEC-2026-4312 | CVE-2026-102598 | 3.1.9 | Idem, nouvelle variante |
| Jinja2 | 3.1.4 | PYSEC-2026-1475 | CVE-2024-56326 | 3.1.5 | Évasion du bac à sable via `str.format` |
| Jinja2 | 3.1.4 | PYSEC-2026-1472 | CVE-2024-56201 | 3.1.5 | Exécution de code si l'attaquant contrôle le contenu et le nom du template |
| Jinja2 | 3.1.4 | PYSEC-2026-1471 | CVE-2025-27516 | 3.1.6 | Évasion du bac à sable via le filtre `\|attr` |
| requests | 2.31.0 | PYSEC-2026-1873 | CVE-2024-35195 | 2.32.0 | `verify=False` conservé pour toute la session : vérification TLS désactivée |
| requests | 2.31.0 | PYSEC-2026-1872 | CVE-2024-47081 | 2.32.4 | Fuite des identifiants `.netrc` à cause d'une mauvaise analyse d'URL |
| requests | 2.31.0 | PYSEC-2026-2275 | CVE-2026-25645 | 2.33.0 | Chemin temporaire prévisible dans `extract_zipped_paths()` |

`gunicorn 22.0.0` et `PyYAML 6.0.2` : aucune vulnérabilité connue. Le problème YAML vient de l'**usage** de `yaml.load`, pas de la bibliothèque. C'est pour ça que pip-audit ne le voit pas et que Bandit le voit : SCA et SAST sont complémentaires.

pip-audit ne donne pas la sévérité. Celle-ci est fournie par Trivy, qui ne retient que les vulnérabilités `HIGH` et `CRITICAL` :

#### Trivy `fs` et Trivy `image` – vulnérabilités HIGH / CRITICAL avec correctif

<!-- TODO : reporter depuis les logs des jobs « SCA » et « Image » : paquet, CVE, sévérité, version corrigée (+ paquets Debian pour l'image) -->

#### Semgrep – Security › Code scanning

<!-- TODO : reporter les alertes de Security › Code scanning (règle, fichier, sévérité) + capture docs/captures/22-code-scanning.png -->

## TP 3C – Corriger et mettre en conformité (`fix/securite`)

### Étape 9 – Corriger le code (test d'abord)

Méthode : pour chaque faille, le test de non-régression est écrit **avant** la correction dans `tests/test_security.py`. On le lance sur l'ancien code pour constater qu'il échoue, puis on corrige et on vérifie qu'il passe. Chaque faille a aussi un test de « fonctionnement normal » : la correction ne doit pas casser l'usage légitime.

| Faille (Bandit) | Test(s) de non-régression | Ancien code | Nouveau code |
|---|---|---|---|
| B608 – injection SQL (`/tasks/search`) | `test_recherche_injection_sql_ne_renvoie_rien` (`?q=' OR '1'='1`) | ❌ renvoie **toutes** les tâches (2 au lieu de 0) | ✅ `[]` |
| | `test_recherche_injection_union_ne_fuit_pas_de_donnees` (`' UNION SELECT 1, sqlite_version(), 0, 'x' --`) | ❌ la version du moteur (`3.49.1`) apparaît dans le champ `title` : **fuite de données** | ✅ `[]` |
| | `test_recherche_legitime_fonctionne_toujours` | ✅ | ✅ |
| B506 – désérialisation YAML (`/tasks/import`) | `test_import_yaml_refuse_objet_python` (`!!python/object/apply:os.system ["echo test-securite-vincitasks"]`) | ❌ `201`, et la commande a **réellement été exécutée** : `test-securite-vincitasks` apparaît dans la sortie capturée par pytest | ✅ `400` |
| | `test_import_yaml_refuse_un_document_qui_n_est_pas_une_liste` | ❌ `201` | ✅ `400` |
| | `test_import_yaml_legitime_fonctionne_toujours` | ✅ | ✅ |
| B104 + débogueur Werkzeug (`wsgi.py`) | `test_serveur_dev_sans_mode_debug` (analyse de `wsgi.py` avec `ast`) | ❌ `debug=True` | ✅ |
| | `test_serveur_dev_n_ecoute_pas_sur_toutes_les_interfaces` | ❌ `host='0.0.0.0'` | ✅ |
| | `test_application_sans_debug_par_defaut` | ✅ | ✅ |

**Avant correction** : `pytest tests/test_security.py` → **6 failed, 3 passed**.
**Après correction** : `pytest tests/test_security.py` → **9 passed**. Suite complète : `pytest tests` → **18 passed**. `ruff check .` → OK. `bandit -r app wsgi.py --severity-level medium` → **aucune anomalie**.

<!-- TODO : capture de l'échec (6 failed) puis du succès (9 passed) → docs/captures/23-tests-securite-echec.png, 24-tests-securite-succes.png -->

Corrections :
- **Recherche** : la saisie est passée en **paramètre** de la requête (`LIKE ? ESCAPE '\'`). Elle est toujours traitée comme une donnée, jamais comme du SQL. Les jokers `%` et `_` saisis par l'utilisateur sont échappés, sinon `?q=%` listerait tout.
- **Import YAML** : `yaml.load(..., Loader=yaml.Loader)` est remplacé par `yaml.safe_load`, qui ne construit que des types simples et lève une erreur sur les balises `!!python/...`. Cette erreur est transformée en `400`. Le contenu est aussi validé : le document doit être une **liste** de titres, sinon `400`. On n'insère en base que ce qu'on attend.
- **Serveur de développement** : `app.run(host="127.0.0.1", port=8000)`, sans `debug=True`. Le débogueur Werkzeug permet d'exécuter du code Python depuis le navigateur dès qu'une erreur survient, il ne doit jamais être joignable. La production n'utilise pas ce bloc : l'image lance `gunicorn` (`Dockerfile`).

**Pourquoi tester `wsgi.py` par analyse du code (`ast`)** : le bloc `if __name__ == "__main__"` n'est pas exécuté lors d'un import. On lit donc les arguments de l'appel `app.run(...)` dans l'arbre syntaxique, sans lancer le serveur. Le test échouera si quelqu'un remet `debug=True` ou `0.0.0.0`.

Remarque : lancé sur l'ancien code, le test YAML a réellement exécuté une commande sur le poste. La charge utile a donc été choisie inoffensive (`echo`). C'est une démonstration concrète de la gravité de la faille B506.

### Étape 10 – Mettre à jour les dépendances

Principe : passer chaque paquet vulnérable à une version **qui corrige toutes ses vulnérabilités connues**, sans changer de version majeure sans raison.

| Paquet | Avant | Après | Vulnérabilités corrigées |
|---|---|---|---|
| Flask | 3.0.3 | **3.1.3** | CVE-2026-27205 |
| Werkzeug | 3.0.3 | **3.1.9** | CVE-2024-49767, CVE-2024-49766, CVE-2025-66221, CVE-2026-21860, CVE-2026-27199, CVE-2026-102598 (la plus récente n'est corrigée qu'en 3.1.9) |
| Jinja2 | 3.1.4 | **3.1.6** | CVE-2024-56326, CVE-2024-56201, CVE-2025-27516 |
| requests | 2.31.0 | **2.34.2** | CVE-2024-35195, CVE-2024-47081, CVE-2026-25645 |
| PyYAML | 6.0.2 | **6.0.5** | Aucune (version corrective, compatible) |
| gunicorn | 22.0.0 | 22.0.0 (inchangé) | Aucune vulnérabilité connue. Le passage en 27.x serait un changement **majeur**, non nécessaire ici |
| pytest (`requirements-dev.txt`) | 8.3.3 | **9.0.3** | PYSEC-2026-1845 : répertoires `/tmp/pytest-of-{user}` prévisibles sous UNIX (déni de service ou élévation de privilèges en local). Concerne directement les runners Linux de la CI |

Les dépendances indirectes résolues sont `MarkupSafe 3.0.4`, `itsdangerous 2.2.0`, `click 8.5.1`, `blinker 1.9.0` et `urllib3 2.8.1`. Elles ne sont pas épinglées dans `requirements.txt`, mais pip-audit les vérifie, car il résout l'arbre complet.

Vérifications :

| Commande | Avant | Après |
|---|---|---|
| `pip-audit -r requirements.txt` | 14 vulnérabilités dans 4 paquets | **No known vulnerabilities found** |
| `pip-audit -r requirements-dev.txt` | + pytest (PYSEC-2026-1845) | **No known vulnerabilities found** |
| `pip check` | – | No broken requirements found |
| `pytest tests` | 18 passed | **18 passed** |
| `ruff check .` | OK | OK |

Remarques :
- Flask 3.1, Werkzeug 3.1 et pytest 9 restent compatibles avec les deux versions de la matrice CI (Python 3.11 et 3.12).
- Le scan Trivy `fs` part du même `requirements.txt` : il doit maintenant passer. Le scan `image` peut encore remonter des vulnérabilités dans les **paquets Debian** de `python:3.12-slim`, que ce fichier ne touche pas. Si l'une d'elles n'a pas de correctif applicable, elle sera documentée dans `.trivyignore` (étape 11).
- Les PR Dependabot ouvertes sur ces mêmes paquets deviennent sans objet une fois cette branche fusionnée : Dependabot les ferme automatiquement.

<!-- TODO : capture pip-audit « No known vulnerabilities found » → docs/captures/25-pip-audit-ok.png -->

### Étape 11 – Documenter une exception (`.trivyignore`)

**Situation** : après l'étape 10, il ne reste **aucune vulnérabilité à accepter** côté dépendances Python. Le fichier contient donc une **exception fictive**, commentée, qui montre le format exigé. Elle reste désactivée (`#`) pour ne masquer aucune vulnérabilité réelle.

Format retenu pour chaque exception :

| Champ | Exemple (fictif) |
|---|---|
| Identifiant | `CVE-2026-99999` |
| Paquet / sévérité | `libexemple 1.2.3-1` (paquet Debian de `python:3.12-slim`), HIGH. Le correctif 1.2.4-1 existe mais n'est pas encore dans l'image de base |
| Justification | La faille touche le module LDAP, que VinciTasks n'utilise pas |
| Mesure compensatoire | Pas d'accès sortant vers un annuaire. Reconstruction dès que l'image de base corrigée est publiée (Dependabot surveille `docker`) |
| Validé par | RSSI + responsable applicatif |
| Date de validation | 2026-12-18 |
| Expiration | **2027-01-17** (validation + 30 jours, règle **R8**) |

Ligne lue par Trivy : `CVE-2026-99999 exp:2027-01-17`

Choix :
- **Expiration appliquée par l'outil, pas seulement écrite en commentaire.** Le suffixe `exp:AAAA-MM-JJ` est géré nativement par Trivy. Après cette date, l'exception n'est plus appliquée, la vulnérabilité refait échouer le pipeline et l'équipe doit réexaminer la situation : un correctif existe-t-il, le risque est-il toujours acceptable ? Une exception ne peut pas être oubliée et devenir permanente.
- **Une exception = un identifiant précis**, jamais un paquet entier. Une nouvelle vulnérabilité sur le même paquet resterait bloquante.
- **Contrôle des changements** : `.trivyignore` est versionné. Tout ajout ou toute prolongation passe donc par une PR relue, et l'historique Git garde qui a accepté quel risque, et quand.
- `security.yml` passe explicitement le fichier aux deux scans bloquants (`trivyignores: .trivyignore` sur les jobs `sca` et `image`). Le comportement ne dépend donc pas du répertoire courant de l'action.
- Lien avec `ignore-unfixed: true` : une vulnérabilité **sans** correctif ne bloque déjà pas (règle R3). `.trivyignore` sert aux vulnérabilités **avec** correctif qu'on ne peut pas appliquer tout de suite. C'est un cas plus rare, qui doit être justifié.

### Étape 12 – Matrice de conformité PSSI (annexe A, v2.1)

Légende : ✅ couverte · ⚠️ partiellement couverte · ❌ **non couverte**.

| Règle | Contrôle automatisé | Où dans le pipeline | Preuve produite | Limite ou risque résiduel |
|---|---|---|---|---|
| **R1** – Aucun secret dans le code ni l'historique, révocation sous 24 h ✅ (détection) / ⚠️ (révocation) | gitleaks sur **tout l'historique** (`fetch-depth: 0`) ; hook pre-commit gitleaks ; *Secret scanning* + *Push protection* GitHub ; Bandit B105 | `security.yml` › `secrets` (check **requis** sur `main`) ; poste du développeur (pre-commit) ; côté serveur GitHub (push) | Logs du job `Secrets (gitleaks)` ; alertes *Security › Secret scanning* ; `.gitleaksignore` (empreintes + date de révocation) ; captures 14, 15, 17 | Détection par motifs et entropie : un secret « lisible » ou hors motif passe (`SECRET_KEY`, et `STORAGE_ACCESS_KEY_ID` selon la version de gitleaks). Le pre-commit est contournable (`--no-verify`, fichier UTF-16 vu comme binaire). **La révocation sous 24 h n'est pas automatisée** : c'est une procédure humaine (étape 2) |
| **R2** – Revue par une personne distincte + approbation tracée avant déploiement ⚠️ | Ruleset `main` : PR obligatoire, *Dismiss stale approvals*, *Code Owners* (`.github/CODEOWNERS`), conversations résolues, status checks requis, pas de force push, bypass list vide. Environnement `production` : *Required reviewers* | GitHub (ruleset) avant fusion ; `cd.yml` › `deploy-production` et `rollback.yml` (`environment: production`) | Historique des PR (relecteurs, commentaires) ; journal d'approbation de l'environnement (qui, quand) ; résumé `$GITHUB_STEP_SUMMARY` (auteur, commit) | **En travail individuel, l'auteur et l'approbateur sont la même personne** (cf. exercice d'incident) : la séparation des rôles n'est réelle qu'en binôme, avec *Prevent self-review* et au moins 1 approbation requise. Le ruleset ne bloque pas une approbation de complaisance |
| **R3** – Aucune vulnérabilité haute/critique **avec correctif** en production ⚠️ | pip-audit (`requirements.txt`) ; Trivy `fs` puis Trivy `image` (`HIGH,CRITICAL`, `ignore-unfixed: true`, `exit-code: 1`) ; Dependabot hebdomadaire (pip, actions, docker) ; scan planifié chaque lundi | `security.yml` › `sca` et `image` (checks **requis**) ; `schedule` hebdomadaire ; Dependabot | Logs des jobs `SCA` et `Image` ; PR Dependabot ; tableaux des étapes 8 et 10 (avant / après) | **L'image scannée n'est pas l'image livrée** : `cd.yml` reconstruit l'image avant de la pousser, sans scan (l'image de base `python:3.12-slim` peut avoir changé entre-temps). Une CVE publiée **après** le déploiement fait échouer le scan du lundi, mais ne retire pas la version en production. pip-audit ne voit pas les paquets système (seul Trivy `image` les voit) |
| **R4** – Analyse de sécurité du code à chaque modification, anomalies moyennes ou plus bloquantes ✅ | Bandit `--severity-level medium` (**bloquant**) ; Semgrep `p/python` + `p/owasp-top-ten` (rapport SARIF) ; tests de non-régression `tests/test_security.py` | `security.yml` › `bandit` (check **requis**), `sast` ; `ci.yml` › `test` (pytest, requis) | Logs Bandit ; alertes *Security › Code scanning* (historique ouvert / corrigé) ; résultats pytest (JUnit archivé) ; étape 9 (6 failed puis 9 passed) | Seul Bandit est bloquant : une anomalie moyenne vue **uniquement par Semgrep** ne bloque pas. Bandit ne couvre que le Python (pas le `Dockerfile`, les workflows ni les templates). Un `# nosec` désactive une alerte sans revue particulière. Le SAST ne voit pas les failles de logique métier |
| **R5** – Image de base minimale maintenue, pas de root, analysée avant publication ⚠️ | `Dockerfile` : `python:3.12-slim`, multi-stage, `USER 10001` (`appuser`, shell `nologin`) ; Trivy `image` ; Dependabot `docker` | `Dockerfile` ; `security.yml` › `image` | Taille de l'image (200 MB contre 1,64 GB) ; `docker exec … id` → `uid=10001(appuser)` ; logs Trivy `image` | **« Avant publication » n'est pas garanti** : le scan tourne dans `security.yml`, alors que `cd.yml` construit et pousse sur GHCR sans scanner l'image publiée. L'utilisateur non-root n'est pas vérifié automatiquement : un `USER root` ajouté passerait les contrôles. L'image de base est référencée par tag, et non par digest |
| **R6** – SBOM produit et **conservé pour chaque version livrée** ⚠️ | Trivy génère un SBOM CycloneDX de l'image, archivé avec `upload-artifact` (90 jours) | `security.yml` › `image` | Artefact `sbom-cyclonedx` (`sbom.cdx.json`) sur chaque run Security | Le SBOM décrit l'image **`vincitasks:scan`**, et non l'image publiée et versionnée par `cd.yml`. Il n'est **pas rattaché à la version** (tag `v1.1.0`, digest) et **disparaît après 90 jours**, alors que la règle demande de le conserver pour chaque version livrée |
| **R7** – Moindre privilège des pipelines, secrets dans un gestionnaire dédié ✅ | `permissions: {}` au niveau des workflows, puis droits par job ; `persist-credentials: false` ; actions épinglées par SHA ; `GITHUB_TOKEN` éphémère ; secrets d'environnement GitHub (`production`), passés par `env:` | Tous les workflows (`ci`, `cd`, `rollback`, `security`) ; *Settings › Environments* | Tableau des permissions (étape 5) ; fichiers de workflow versionnés ; valeurs masquées `***` dans les logs | C'est un contrôle **par configuration**, pas une vérification automatique : rien n'empêche une PR d'ajouter `permissions: write-all` (seule la revue CODEOWNERS de `.github/workflows/` la verrait). Les secrets GitHub ne sont pas un coffre dédié (pas de rotation ni d'audit d'accès fin) |
| **R8** – Dérogation justifiée, validée par le RSSI, 30 jours maximum ⚠️ | `.trivyignore` : une entrée par identifiant avec `exp:AAAA-MM-JJ`, **expiration appliquée par Trivy** ; `.gitleaksignore` (secrets révoqués) ; `ignore-unfixed` limité à l'absence de correctif | `security.yml` › `sca` et `image` (`trivyignores: .trivyignore`) ; fichiers versionnés | `.trivyignore` commenté (justification, validé par, dates) ; historique Git et PR de chaque ajout | **La validation par le RSSI n'est pas imposée techniquement** : aucune règle CODEOWNERS ne protège `.trivyignore` ni `.gitleaksignore`. Le champ « validé par » est déclaratif. `.gitleaksignore` n'a pas d'expiration, ce qui est acceptable car le secret est révoqué |
| **R9** – Tests de sécurité **dynamiques** en recette avant la production ❌ **non couverte** | Aucun | – (entre `deploy-recette` et `deploy-production`, seul un test de fumée `/health` est exécuté) | Aucune | Une faille visible uniquement à l'exécution (en-têtes, cookies, configuration du serveur, injections non vues en SAST) peut atteindre la production. Voir les propositions ci-dessous |
| **R10** – Journaux et preuves conservés au moins 90 jours ⚠️ | Rétention des artefacts (`retention-days: 90` pour le SBOM) ; rétention des logs Actions du dépôt (90 jours par défaut) ; alertes Code scanning conservées par GitHub | *Settings › Actions › General › Artifact and log retention* ; `security.yml` › `image` ; `ci.yml` (rapports JUnit) | Artefacts SBOM et JUnit ; historique des runs ; alertes Code scanning ; historique Git et PR | La conservation repose sur un **réglage du dépôt**, que quelqu'un peut baisser, et sur la valeur par défaut, égale au minimum exigé. Rien n'est archivé hors de GitHub : un dépôt supprimé efface les preuves |

#### Propositions pour les règles non ou partiellement couvertes

| Règle | Proposition |
|---|---|
| **R9** (non couverte) | Ajouter dans `cd.yml` un job `dast` **entre `deploy-recette` et `deploy-production`** (`needs: deploy-recette`) qui lance **OWASP ZAP baseline** (`zaproxy/action-baseline`, épinglée par SHA) contre l'URL de recette, avec un fichier de règles versionné (`zap-rules.tsv`) : alertes `FAIL` bloquantes, `WARN` en rapport. `deploy-production` dépendrait alors de `dast`. Le rapport HTML serait archivé 90 jours (R10) |
| **R3 / R5 / R6** | Dans `cd.yml` › `image` : construire avec `load: true`, **scanner l'image avec Trivy** (mêmes seuils, `.trivyignore`), générer le **SBOM de cette image**, puis seulement la pousser. Attacher le SBOM à la release (`gh release upload "$GITHUB_REF_NAME" sbom.cdx.json`) ou en attestation (`actions/attest-sbom`) pour qu'il soit lié au digest et conservé pour chaque version. Épingler `python:3.12-slim` par digest (Dependabot le mettra à jour) |
| **R3** (après déploiement) | Faire échouer le scan planifié avec une **notification** (issue automatique ou alerte) pour déclencher une nouvelle version corrigée sans attendre un commit |
| **R5** (non-root) | Ajouter un contrôle automatique : `docker inspect --format '{{.Config.User}}' image` ≠ vide / `root` dans le job `image`, ou une règle Hadolint/Trivy `config` (`DS002` : image exécutée en root) |
| **R2** | En binôme : *Required approvals* ≥ 1 sur `main` et *Prevent self-review* sur `production`. Garder la bypass list vide |
| **R4** | Rendre Semgrep bloquant sur les sévérités `ERROR` (`--severity ERROR --error`), ou ajouter **CodeQL** (`security-extended`) comme check requis (bonus). Interdire `# nosec` sans justification (règle Semgrep personnalisée) |
| **R7** | Ajouter un linter de workflows (**zizmor** ou **actionlint**) en check requis, pour détecter les permissions excessives, les actions non épinglées et les injections `${{ }}`. À terme, utiliser un coffre (Vault, Azure Key Vault) avec rotation |
| **R8** | Ajouter dans `.github/CODEOWNERS` : `/.trivyignore @rssi` et `/.gitleaksignore @rssi`, avec *Require review from Code Owners* : toute dérogation exige alors l'approbation du RSSI, tracée dans la PR |
| **R10** | Fixer explicitement la rétention à ≥ 90 jours dans *Settings › Actions*, et exporter périodiquement les preuves (SBOM, SARIF, rapports de scan) vers un stockage externe à conservation contrôlée (bucket avec verrouillage d'objets) |

**Bilan** : 2 règles couvertes (R4, R7), 7 partiellement couvertes (R1, R2, R3, R5, R6, R8, R10) et **1 non couverte (R9)**. Le point faible principal est le **décalage entre ce qui est scanné et ce qui est livré** : les contrôles portent sur le code de la PR et sur une image reconstruite pour le scan, et non sur l'artefact exact publié par `cd.yml`. Le rapprocher (scan, SBOM et signature sur le digest publié) couvrirait d'un coup R3, R5 et R6.

## Jour 4 – DAST, IAST et performance du pipeline (`feat/dast`)

### Étape 1 – DAST avec OWASP ZAP

**`zap-rules.tsv`** (à la racine) : une règle par ligne, au format `identifiant<TAB>FAIL|WARN|IGNORE<TAB>(commentaire)`. Les séparateurs doivent être de **vraies tabulations** : un éditeur qui les remplace par des espaces rend la ligne illisible pour ZAP, et la règle est alors silencieusement ignorée. `.gitattributes` force donc `*.tsv text eol=lf`, comme pour les scripts `.sh` au jour 2 : pas de CRLF introduit par Git sous Windows.

**`.github/workflows/dast.yml`** :

| Élément | Choix | Pourquoi |
|---|---|---|
| Déclencheurs | `workflow_run` (`workflows: [CD]`, `types: [completed]`) + `workflow_dispatch` | Scanner chaque version livrée par le CD, ou à la demande |
| Condition | `if: workflow_dispatch` **ou** `workflow_run.conclusion == 'success'` | Inutile de scanner une version qui n'a pas pu être construite ou déployée |
| Code scanné | `checkout` par défaut (dernier commit de `main`) | Voir l'alerte Semgrep ci-dessous : ne pas exécuter le code du workflow déclencheur avec les droits du dépôt |
| Recette simulée | `docker build` (`APP_VERSION=dast`), `scripts/deploy.sh dast`, `scripts/smoke-test.sh dast`, puis `POST /tasks` | Mêmes scripts qu'au jour 2. Le test de fumée garantit que ZAP attaque une application **démarrée**. La tâche créée donne à ZAP une réponse contenant des données |
| Scan | `zap-baseline.py -t http://localhost:8000/tasks -c zap-rules.tsv -r zap-rapport.html -J zap-rapport.json -I` | Scan **passif** (aucune attaque active, durée courte) : `FAIL` fait échouer le job, `WARN` est signalé sans bloquer (`-I`), `IGNORE` est masqué |
| Image ZAP | `ghcr.io/zaproxy/zaproxy@sha256:d0fa70b1…` (tag `stable` au 2026-12-18) | Même politique que pour les actions (étape 5 du jour 3) : le tag `stable` est reconstruit régulièrement, le digest est immuable |
| Rapports | `upload-artifact` (`if: always()`, `retention-days: 90`) | Le rapport est disponible **même si le scan échoue**, c'est justement là qu'il est utile. C'est la preuve de R9, conservée 90 jours (R10) |
| Sécurité du workflow | `permissions: {}` puis `contents: read` ; `persist-credentials: false` ; `timeout-minutes: 15` ; `concurrency` | Moindre privilège (R7). Un scan bloqué ne consomme pas 6 h de runner. Un nouveau CD annule le scan devenu obsolète |

**Alerte Semgrep sur notre propre workflow** : la première version de `dast.yml` faisait `checkout` avec `ref: ${{ github.event.workflow_run.head_sha }}`, pour scanner exactement le commit livré. Sur la PR #27, le job SAST (Semgrep) a levé l'alerte `yaml.github-actions.security.workflow-run-target-code-checkout`, publiée comme commentaire de revue par `github-advanced-security`. La règle *Require conversation resolution* du ruleset a alors **bloqué la fusion**.
- **Le risque** : un workflow `workflow_run` s'exécute dans le contexte du dépôt (jetons, secrets, cache). S'il récupère et exécute le code du workflow déclencheur, et que celui-ci tournait sur la PR d'un fork, un attaquant ferait exécuter son code avec ces droits.
- **Dans notre cas**, ce n'était pas exploitable, puisque le CD ne tourne que sur `main` et sur les tags. Mais la configuration le deviendrait dès qu'un déclencheur `pull_request` serait ajouté au CD.
- **La décision** : corriger plutôt que créer une exception. La ligne `ref:` est supprimée : le checkout par défaut d'un `workflow_run` prend le dernier commit de la branche par défaut. Le compromis est faible : si `main` avance pendant le CD, on scanne un commit légèrement plus récent que celui livré.
- **Ce que ça montre** : les contrôles du jour 3 s'appliquent aussi au code du pipeline lui-même. Le SAST a détecté une faiblesse dans le workflow de sécurité qu'on venait d'écrire, et le ruleset a empêché qu'elle arrive sur `main`.

**Contrainte GitHub** : un workflow déclenché par `workflow_run` ou `workflow_dispatch` n'est pris en compte que **s'il existe sur la branche par défaut** (`main`). Le DAST ne pourra donc être lancé qu'une fois `dast.yml` fusionné dans `main`.

**Limite par rapport à R9** : le workflow CD se termine **après** `deploy-production`. Déclenché sur `completed`, le DAST s'exécute donc **après** la mise en production : il **détecte**, mais **n'empêche pas** une version vulnérable d'y arriver. Pour respecter la lettre de R9 (« avant toute mise en production »), il faudrait intégrer le scan comme job de `cd.yml` entre `deploy-recette` et `deploy-production` (`needs: dast`), comme proposé dans la matrice PSSI du jour 3.

#### Alertes du premier scan et décisions

<!-- TODO : après le premier run DAST, reporter chaque alerte du rapport HTML (identifiant, nom, risque, nombre d'URL) et la décision FAIL / WARN / IGNORE justifiée par la PSSI ; capture → docs/captures/26-dast-zap-rapport.png -->
