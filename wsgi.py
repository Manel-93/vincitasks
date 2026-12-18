from app import create_app

app = create_app()

if __name__ == "__main__":
    # Serveur de développement uniquement : écoute en local, sans débogueur Werkzeug.
    # En production, l'image lance gunicorn (voir Dockerfile).
    app.run(host="127.0.0.1", port=8000)
