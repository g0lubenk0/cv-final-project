"""Операции компьютерного зрения на готовых функциях OpenCV.

Модуль ничего не знает про Flask и HTTP: на вход приходит BGR-массив,
на выход: обработанный массив и словарь с метаданными для интерфейса.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

from . import style_transfer as style_transfer_module
from .errors import UnknownOperationError

FACE_COLOR = (86, 196, 92)
EDGE_COLOR = (88, 214, 88)

MIN_FACE_SIZE_RATIO = 12

_cascade: cv2.CascadeClassifier | None = None


def _face_cascade() -> cv2.CascadeClassifier:
    """Ленивая загрузка каскада Хаара: файл уже лежит внутри opencv-python."""
    global _cascade
    if _cascade is None:
        cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        cascade = cv2.CascadeClassifier(str(cascade_path))
        if cascade.empty():
            raise RuntimeError(f"Не удалось загрузить каскад Хаара: {cascade_path}")
        _cascade = cascade
    return _cascade


def detect_faces(image: np.ndarray, **_options: Any) -> tuple[np.ndarray, dict]:
    """Ищет лица каскадом Хаара и обводит их прямоугольниками."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)

    short_side = min(image.shape[:2])
    min_size = max(24, int(short_side / MIN_FACE_SIZE_RATIO))

    boxes = _face_cascade().detectMultiScale(
        gray,
        scaleFactor=1.1,
        minNeighbors=5,
        minSize=(min_size, min_size),
    )

    result = image.copy()
    thickness = max(2, round(short_side / 300))
    for x, y, width, height in boxes:
        cv2.rectangle(result, (x, y), (x + width, y + height), FACE_COLOR, thickness)

    return result, {"faces": int(len(boxes))}


def denoise(image: np.ndarray, **_options: Any) -> tuple[np.ndarray, dict]:
    """Убирает шум: медианный фильтр гасит выбросы, билатеральный сглаживает фон."""
    median = cv2.medianBlur(image, 3)
    result = cv2.bilateralFilter(median, d=9, sigmaColor=75, sigmaSpace=75)
    return result, {"filter": "median+bilateral"}


def find_edges(image: np.ndarray, **_options: Any) -> tuple[np.ndarray, dict]:
    """Детектор Кэнни: контуры рисуются поверх исходного изображения."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, threshold1=70, threshold2=180)

    edges = cv2.dilate(edges, np.ones((2, 2), np.uint8), iterations=1)

    result = image.copy()
    result[edges > 0] = EDGE_COLOR

    density = float(np.count_nonzero(edges)) / edges.size * 100
    return result, {"edge_density": round(density, 1)}


def apply_style(image: np.ndarray, style: str = "", **_options: Any) -> tuple[np.ndarray, dict]:
    """Переносит художественный стиль готовой моделью Fast Neural Style."""
    return style_transfer_module.stylize(image, style)


@dataclass(frozen=True)
class Operation:
    """Описание операции для API и интерфейса."""

    name: str
    title: str
    handler: Callable[..., tuple[np.ndarray, dict]]


OPERATIONS: dict[str, Operation] = {
    "detect_faces": Operation("detect_faces", "Найти и выделить лица", detect_faces),
    "denoise": Operation("denoise", "Убрать шум", denoise),
    "find_edges": Operation("find_edges", "Найти контуры предметов", find_edges),
    "style_transfer": Operation("style_transfer", "Перенести стиль", apply_style),
}


def available_operations() -> list[dict]:
    """Список операций для интерфейса: имя и подпись."""
    return [{"name": op.name, "title": op.title} for op in OPERATIONS.values()]


def run_operation(
    name: str, image: np.ndarray, options: dict | None = None
) -> tuple[np.ndarray, dict]:
    """Выполняет операцию по имени и добавляет служебные метаданные."""
    operation = OPERATIONS.get(name)
    if operation is None:
        known = ", ".join(OPERATIONS)
        raise UnknownOperationError(
            f"Неизвестная операция «{name}». Доступные операции: {known}."
        )

    started = time.perf_counter()
    result, meta = operation.handler(image, **(options or {}))
    elapsed_ms = (time.perf_counter() - started) * 1000

    meta = {
        **meta,
        "operation": operation.name,
        "elapsed_ms": round(elapsed_ms, 1),
    }
    return result, meta
