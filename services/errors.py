"""Ошибки приложения, которые превращаются в понятные JSON-ответы."""

from __future__ import annotations


class AppError(Exception):
    """Ожидаемая ошибка: сообщение показывается пользователю в интерфейсе."""

    status = 400
    code = "bad_request"

    def __init__(self, message: str, *, status: int | None = None, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if status is not None:
            self.status = status
        if code is not None:
            self.code = code


class UploadError(AppError):
    """Файл не принят: не выбран, неверный формат, повреждён."""

    status = 400
    code = "invalid_upload"


class PayloadTooLargeError(UploadError):
    """Файл превышает допустимый размер."""

    status = 413
    code = "file_too_large"


class UnknownOperationError(AppError):
    """Запрошена операция, которой нет в реестре."""

    status = 400
    code = "unknown_operation"


class UnknownStyleError(AppError):
    """Запрошен стиль переноса, которого нет в списке."""

    status = 400
    code = "unknown_style"


class ModelMissingError(AppError):
    """Файл модели не скачан, операция временно недоступна."""

    status = 503
    code = "model_missing"
