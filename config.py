"""Настройки приложения: пути к папкам и допустимые форматы файлов."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
EXAMPLES_DIR = BASE_DIR / "examples"

ALLOWED_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".webp"})
ALLOWED_FORMATS_HUMAN = "JPG, PNG, BMP или WebP"
