"""Перенос стиля готовыми моделями Fast Neural Style через cv2.dnn.

Модели взяты из ONNX Model Zoo (candy, mosaic, udnie). Сеть полностью свёрточная,
поэтому принимает изображение любого размера. Вход подаётся в RGB с диапазоном
0..255, выход приводится к BGR и обрезается по границам 0..255.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

import config

from .errors import ModelMissingError, UnknownStyleError


@dataclass(frozen=True)
class Style:
    """Описание стиля: имя для API, подпись и файл модели."""

    name: str
    title: str
    filename: str
    url: str


MODEL_BASE_URL = "https://huggingface.co/onnxmodelzoo"

STYLES: dict[str, Style] = {
    "candy": Style("candy", "Candy", "candy-8.onnx", f"{MODEL_BASE_URL}/candy-8/resolve/main/candy-8.onnx"),
    "mosaic": Style("mosaic", "Mosaic", "mosaic-8.onnx", f"{MODEL_BASE_URL}/mosaic-8/resolve/main/mosaic-8.onnx"),
    "udnie": Style("udnie", "Udnie", "udnie-8.onnx", f"{MODEL_BASE_URL}/udnie-8/resolve/main/udnie-8.onnx"),
}
DEFAULT_STYLE = "mosaic"

_nets: dict[str, cv2.dnn.Net] = {}
_nets_lock = threading.Lock()
_forward_lock = threading.Lock()


def model_path(style: Style) -> Path:
    """Путь к файлу модели. Читается из config на каждом вызове, чтобы настройку можно было подменить в тестах."""
    return Path(config.MODELS_DIR) / style.filename


def is_available(name: str) -> bool:
    style = STYLES.get(name)
    return bool(style and model_path(style).is_file())


def available_styles() -> list[dict]:
    """Список стилей для интерфейса с признаком, скачана ли модель."""
    return [
        {"name": style.name, "title": style.title, "available": model_path(style).is_file()}
        for style in STYLES.values()
    ]


def resolve_style(name: str | None) -> Style:
    """Проверяет имя стиля и наличие файла модели до запуска инференса."""
    key = (name or "").strip().lower() or DEFAULT_STYLE
    style = STYLES.get(key)
    if style is None:
        raise UnknownStyleError(
            f"Неизвестный стиль «{key}». Доступные стили: {', '.join(STYLES)}."
        )

    path = model_path(style)
    if not path.is_file():
        raise ModelMissingError(
            f"Модель стиля «{style.title}» не скачана ({style.filename}). "
            "Выполните в папке проекта: python download_models.py"
        )

    return style


def _load_net(style: Style) -> cv2.dnn.Net:
    with _nets_lock:
        net = _nets.get(style.name)
        if net is None:
            net = cv2.dnn.readNetFromONNX(str(model_path(style)))
            net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
            net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
            _nets[style.name] = net
        return net


def stylize(image: np.ndarray, style_name: str | None = None) -> tuple[np.ndarray, dict]:
    """Стилизует BGR-изображение и возвращает результат того же размера."""
    style = resolve_style(style_name)
    height, width = image.shape[:2]

    scale = min(1.0, config.MAX_STYLE_SIDE / max(height, width))
    if scale < 1.0:
        work = cv2.resize(
            image,
            (max(1, round(width * scale)), max(1, round(height * scale))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        work = image

    net = _load_net(style)
    blob = cv2.dnn.blobFromImage(
        work, scalefactor=1.0, size=(work.shape[1], work.shape[0]), swapRB=True, crop=False
    )

    with _forward_lock:
        net.setInput(blob)
        output = net.forward()

    styled = np.clip(output[0].transpose(1, 2, 0), 0, 255).astype(np.uint8)
    styled = cv2.cvtColor(styled, cv2.COLOR_RGB2BGR)

    if styled.shape[:2] != (height, width):
        styled = cv2.resize(styled, (width, height), interpolation=cv2.INTER_LINEAR)

    meta = {
        "style": style.name,
        "style_title": style.title,
        "model": style.filename,
        "style_scaled": scale < 1.0,
    }
    return styled, meta
