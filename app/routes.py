import yaml
from flask import Blueprint, current_app, jsonify, request

from app.db import get_db

bp = Blueprint("api", __name__)

VALID_PRIORITIES = {"basse", "normale", "haute"}


def _to_dict(row):
    return {
        "id": row["id"],
        "title": row["title"],
        "done": bool(row["done"]),
        "priorite": row["priority"],
    }


@bp.get("/health")
def health():
    return jsonify(status="ok", version=current_app.config["APP_VERSION"])


@bp.get("/tasks")
def list_tasks():
    rows = get_db().execute("SELECT * FROM tasks ORDER BY id").fetchall()
    return jsonify([_to_dict(r) for r in rows])


@bp.post("/tasks")
def create_task():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    if not title:
        return jsonify(error="Le champ 'title' est obligatoire"), 400

    priorite = data.get("priorite", "normale")
    if priorite not in VALID_PRIORITIES:
        return jsonify(error="Le champ 'priorite' doit être basse, normale ou haute"), 400

    db = get_db()
    cur = db.execute(
        "INSERT INTO tasks (title, priority) VALUES (?, ?)",
        (title, priorite),
    )
    db.commit()
    row = db.execute("SELECT * FROM tasks WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(_to_dict(row)), 201


@bp.get("/tasks/<int:task_id>")
def get_task(task_id):
    row = get_db().execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if row is None:
        return jsonify(error="Tâche introuvable"), 404
    return jsonify(_to_dict(row))


@bp.post("/tasks/<int:task_id>/done")
def complete_task(task_id):
    db = get_db()
    cur = db.execute("UPDATE tasks SET done = 1 WHERE id = ?", (task_id,))
    db.commit()
    if cur.rowcount == 0:
        return jsonify(error="Tâche introuvable"), 404
    return get_task(task_id)


@bp.get("/tasks/search")
def search_tasks():
    q = request.args.get("q", "")
    # Requête paramétrée : la saisie est une donnée, jamais du SQL (CWE-89).
    # Les jokers LIKE (% et _) saisis par l'utilisateur sont échappés.
    motif = "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    rows = get_db().execute(
        "SELECT * FROM tasks WHERE title LIKE ? ESCAPE '\\' ORDER BY id", (motif,)
    ).fetchall()
    return jsonify([_to_dict(r) for r in rows])


@bp.post("/tasks/import")
def import_tasks():
    """Importe une liste de tâches au format YAML."""
    # safe_load ne construit que des types simples (str, int, list, dict...) :
    # les balises !!python/... sont refusées au lieu d'être exécutées (CWE-502).
    try:
        data = yaml.safe_load(request.get_data(as_text=True))
    except yaml.YAMLError:
        return jsonify(error="Document YAML invalide ou non autorisé"), 400
    if not isinstance(data, list) or not all(isinstance(i, (str, int, float)) for i in data):
        return jsonify(error="Le document doit être une liste de titres"), 400

    db = get_db()
    for item in data:
        db.execute("INSERT INTO tasks (title) VALUES (?)", (str(item),))
    db.commit()
    return jsonify(imported=len(data)), 201
