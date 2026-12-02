"""Настройки приложения: лимиты загрузки и параметры обработки."""

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
EXAMPLES_DIR = BASE_DIR / "examples"
MODELS_DIR = BASE_DIR / "models"

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_CONTENT_LENGTH = MAX_IMAGE_BYTES + 512 * 1024

ALLOWED_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".webp"})
ALLOWED_FORMATS_HUMAN = "JPG, PNG, BMP или WebP"

MAX_PROCESS_SIDE = 1920
MIN_IMAGE_SIDE = 32

MAX_STYLE_SIDE = 1280

JPEG_QUALITY = 92
