"""Веб-сервер «Умного фоторедактора»: Flask + OpenCV.

Запуск:  python app.py  →  http://127.0.0.1:5000
"""

from __future__ import annotations

import logging
import os

from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

import config
from services import cv_ops, style_transfer
from services.errors import AppError, UnknownOperationError
from services.image_io import decode_image, encode_jpeg, fit_for_processing
from services.validation import read_upload


def create_app() -> Flask:
    """Собирает приложение: маршруты, лимиты и обработчики ошибок."""
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH
    app.json.ensure_ascii = False

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    @app.get("/")
    def index():
        return send_from_directory(str(config.STATIC_DIR), "index.html")

    @app.get("/api/operations")
    def operations():
        return jsonify(
            {
                "operations": cv_ops.available_operations(),
                "styles": style_transfer.available_styles(),
            }
        )

    @app.post("/api/process")
    def process():
        operation_name = (request.form.get("operation") or "").strip()

        if not operation_name:
            raise AppError(
                "Не указана операция обработки. Передайте параметр operation.",
                code="missing_operation",
            )

        if operation_name not in cv_ops.OPERATIONS:
            raise UnknownOperationError(
                f"Неизвестная операция «{operation_name}». "
                f"Доступные операции: {', '.join(cv_ops.OPERATIONS)}."
            )

        options: dict[str, str] = {}
        if operation_name == "style_transfer":
            options["style"] = style_transfer.resolve_style(request.form.get("style")).name

        raw = read_upload(request.files.get("image"))
        image = decode_image(raw)
        image, was_scaled = fit_for_processing(image)

        result, meta = cv_ops.run_operation(operation_name, image, options)
        payload = encode_jpeg(result)

        response = Response(payload, mimetype="image/jpeg")
        response.headers["X-Operation"] = meta["operation"]
        response.headers["X-Elapsed-Ms"] = str(meta["elapsed_ms"])
        response.headers["X-Scaled"] = "1" if was_scaled else "0"
        if "faces" in meta:
            response.headers["X-Faces"] = str(meta["faces"])
        if "edge_density" in meta:
            response.headers["X-Edge-Density"] = str(meta["edge_density"])
        if "style" in meta:
            response.headers["X-Style"] = meta["style"]
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/examples/<path:name>")
    def example_file(name: str):
        """Отдаёт примеры из папки examples, чтобы демо работало без файлов на диске."""
        if os.path.splitext(name)[1].lower() not in config.ALLOWED_EXTENSIONS:
            raise AppError("Пример не найден.", status=404, code="not_found")
        return send_from_directory(str(config.EXAMPLES_DIR), name, max_age=3600)

    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    @app.errorhandler(AppError)
    def handle_app_error(error: AppError):
        return jsonify({"error": error.message, "code": error.code}), error.status

    @app.errorhandler(RequestEntityTooLarge)
    def handle_too_large(error: RequestEntityTooLarge):
        limit_mb = config.MAX_IMAGE_BYTES // (1024 * 1024)
        return (
            jsonify(
                {
                    "error": f"Файл слишком большой: максимум {limit_mb} МБ. "
                    "Уменьшите изображение и повторите попытку.",
                    "code": "file_too_large",
                }
            ),
            413,
        )

    @app.errorhandler(HTTPException)
    def handle_http_error(error: HTTPException):
        return (
            jsonify(
                {
                    "error": error.description or "Ошибка запроса.",
                    "code": (error.name or "http_error").lower().replace(" ", "_"),
                }
            ),
            error.code or 500,
        )

    @app.errorhandler(Exception)
    def handle_unexpected_error(error: Exception):
        app.logger.exception("Необработанная ошибка при обработке запроса")
        return (
            jsonify(
                {
                    "error": "Внутренняя ошибка сервера. Попробуйте ещё раз "
                    "или загрузите другое изображение.",
                    "code": "internal_error",
                }
            ),
            500,
        )

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.logger.info("Интерфейс доступен по адресу http://127.0.0.1:%s", port)
    app.run(host="127.0.0.1", port=port, debug=False)
