"""Веб-сервер «Умного фоторедактора»: Flask + OpenCV.

Запуск:  python app.py  →  http://127.0.0.1:5000
"""

from __future__ import annotations

import os

from flask import Flask, send_from_directory

import config


def create_app() -> Flask:
    """Собирает приложение: статика и примеры изображений."""
    app = Flask(__name__, static_folder="static", static_url_path="/static")

    @app.get("/")
    def index():
        return send_from_directory(str(config.STATIC_DIR), "index.html")

    @app.get("/examples/<path:name>")
    def example_file(name: str):
        """Отдаёт примеры из папки examples."""
        if os.path.splitext(name)[1].lower() not in config.ALLOWED_EXTENSIONS:
            return {"error": "Пример не найден.", "code": "not_found"}, 404
        return send_from_directory(str(config.EXAMPLES_DIR), name, max_age=3600)

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.logger.info("Интерфейс доступен по адресу http://127.0.0.1:%s", port)
    app.run(host="127.0.0.1", port=port, debug=False)
