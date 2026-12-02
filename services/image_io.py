"""Преобразования между байтами файла, массивами OpenCV и JPEG."""

from __future__ import annotations

import cv2
import numpy as np

import config

from .errors import UploadError


def decode_image(data: bytes) -> np.ndarray:
    """Декодирует байты в цветное BGR-изображение, проверяя, что это картинка."""
    if not data:
        raise UploadError("Файл пустой. Выберите другое изображение.")

    buffer = np.frombuffer(data, dtype=np.uint8)
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)

    if image is None:
        raise UploadError(
            "Не удалось прочитать изображение: файл повреждён или это не картинка. "
            f"Поддерживаются {config.ALLOWED_FORMATS_HUMAN}."
        )

    height, width = image.shape[:2]
    if min(height, width) < config.MIN_IMAGE_SIDE:
        raise UploadError(
            f"Изображение слишком маленькое ({width}×{height} px). "
            f"Минимальная сторона: {config.MIN_IMAGE_SIDE} px."
        )

    return image


def fit_for_processing(
    image: np.ndarray, max_side: int = config.MAX_PROCESS_SIDE
) -> tuple[np.ndarray, bool]:
    """Уменьшает изображение до max_side по длинной стороне.

    Возвращает пару (изображение, был_ли_масштаб_уменьшен).
    """
    height, width = image.shape[:2]
    longest = max(height, width)
    if longest <= max_side:
        return image, False

    scale = max_side / longest
    resized = cv2.resize(
        image,
        (max(1, round(width * scale)), max(1, round(height * scale))),
        interpolation=cv2.INTER_AREA,
    )
    return resized, True


def encode_jpeg(image: np.ndarray) -> bytes:
    """Кодирует BGR-изображение в JPEG для ответа клиенту."""
    ok, buffer = cv2.imencode(
        ".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), config.JPEG_QUALITY]
    )
    if not ok:
        raise RuntimeError("Не удалось закодировать результат в JPEG.")
    return buffer.tobytes()
