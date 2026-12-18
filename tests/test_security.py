"""Tests de non-régression de sécurité (TP 3C, étape 9).

Chaque test correspond à une faille détectée par Bandit dans le pipeline de sécurité :
il échoue sur le code vulnérable et passe une fois la faille corrigée.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _create(client, title):
    resp = client.post("/tasks", json={"title": title})
    assert resp.status_code == 201


# --- B608 : injection SQL dans /tasks/search -------------------------------------


def test_recherche_injection_sql_ne_renvoie_rien(client):
    _create(client, "Préparer la démo")
    _create(client, "Rédiger le rapport")

    resp = client.get("/tasks/search", query_string={"q": "' OR '1'='1"})

    assert resp.status_code == 200
    assert resp.get_json() == []


def test_recherche_injection_union_ne_fuit_pas_de_donnees(client):
    _create(client, "Tâche normale")

    resp = client.get(
        "/tasks/search",
        query_string={"q": "' UNION SELECT 1, sqlite_version(), 0, 'x' --"},
    )

    assert resp.status_code == 200
    assert resp.get_json() == []


def test_recherche_legitime_fonctionne_toujours(client):
    _create(client, "Préparer la démo")
    _create(client, "Rédiger le rapport")

    resp = client.get("/tasks/search", query_string={"q": "démo"})

    assert [t["title"] for t in resp.get_json()] == ["Préparer la démo"]


# --- B506 : désérialisation YAML non sûre dans /tasks/import ----------------------


def test_import_yaml_refuse_objet_python(client):
    # Charge utile inoffensive (echo), mais qui serait exécutée par yaml.Loader.
    payload = '!!python/object/apply:os.system ["echo test-securite-vincitasks"]'

    resp = client.post("/tasks/import", data=payload, content_type="application/x-yaml")

    assert resp.status_code == 400


def test_import_yaml_refuse_un_document_qui_n_est_pas_une_liste(client):
    resp = client.post(
        "/tasks/import", data="titre: pas une liste", content_type="application/x-yaml"
    )

    assert resp.status_code == 400


def test_import_yaml_legitime_fonctionne_toujours(client):
    payload = "- Acheter du café\n- Relire la PR\n"

    resp = client.post("/tasks/import", data=payload, content_type="application/x-yaml")

    assert resp.status_code == 201
    assert resp.get_json() == {"imported": 2}
    titres = [t["title"] for t in client.get("/tasks").get_json()]
    assert titres == ["Acheter du café", "Relire la PR"]


# --- B104 + débogueur Werkzeug : serveur de développement dans wsgi.py ------------


def _appels_run(fichier):
    """Renvoie les mots-clés (nom -> valeur littérale) de chaque appel `*.run(...)`."""
    arbre = ast.parse((ROOT / fichier).read_text(encoding="utf-8"))
    appels = []
    for noeud in ast.walk(arbre):
        if (
            isinstance(noeud, ast.Call)
            and isinstance(noeud.func, ast.Attribute)
            and noeud.func.attr == "run"
        ):
            kwargs = {}
            for kw in noeud.keywords:
                try:
                    kwargs[kw.arg] = ast.literal_eval(kw.value)
                except ValueError:
                    kwargs[kw.arg] = None  # valeur dynamique (ex. variable d'environnement)
            appels.append(kwargs)
    return appels


def test_serveur_dev_sans_mode_debug():
    for kwargs in _appels_run("wsgi.py"):
        # debug=True active le débogueur Werkzeug : exécution de code à distance.
        assert kwargs.get("debug") is not True


def test_serveur_dev_n_ecoute_pas_sur_toutes_les_interfaces():
    for kwargs in _appels_run("wsgi.py"):
        # Le serveur de développement ne doit écouter qu'en local.
        assert kwargs.get("host") not in ("0.0.0.0", "::")


def test_application_sans_debug_par_defaut():
    from app import create_app

    app = create_app({"DATABASE": ":memory:"})
    assert app.debug is False
