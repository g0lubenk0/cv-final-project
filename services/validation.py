"""Проверка загруженного файла до передачи его в OpenCV."""

from __future__ import annotations

from pathlib import Path

from werkzeug.datastructures import FileStorage

import config

from .errors import PayloadTooLargeError, UploadError

MEGABYTE = 1024 * 1024


def read_upload(storage: FileStorage | None) -> bytes:
    """Читает файл из multipart-запроса, проверяя наличие, формат и размер."""
    if storage is None or not (storage.filename or "").strip():
        raise UploadError("Файл не выбран. Прикрепите изображение и попробуйте снова.")

    suffix = Path(storage.filename).suffix.lower()
    if suffix not in config.ALLOWED_EXTENSIONS:
        raise UploadError(
            f"Неподдерживаемый формат файла «{suffix or 'без расширения'}». "
            f"Разрешены {config.ALLOWED_FORMATS_HUMAN}."
        )

    data = storage.read(config.MAX_IMAGE_BYTES + 1)

    if not data:
        raise UploadError("Файл пустой. Выберите другое изображение.")

    if len(data) > config.MAX_IMAGE_BYTES:
        size_mb = len(data) / MEGABYTE
        raise PayloadTooLargeError(
            f"Файл больше 10 МБ ({size_mb:.1f} МБ). "
            "Уменьшите изображение или выберите файл поменьше."
        )

    return data
