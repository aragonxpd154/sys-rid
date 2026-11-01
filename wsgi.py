"""Ponto de entrada WSGI (gunicorn wsgi:app)."""
from sysrid import create_app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8091, debug=True)
