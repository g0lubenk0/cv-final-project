"""Скачивание моделей переноса стиля в папку models.

Модели Fast Neural Style из ONNX Model Zoo (candy, mosaic, udnie),
примерно по 6,7 МБ каждая. Скрипт можно запускать повторно:
уже скачанные файлы он пропускает.
"""

from __future__ import annotations

import sys
import urllib.request
from pathlib import Path

import config
from services import style_transfer

CHUNK_SIZE = 1024 * 1024


def download(url: str, destination: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "smart-photo-filter/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        total = int(response.headers.get("Content-Length") or 0)
        downloaded = 0
        with open(destination, "wb") as file:
            while True:
                chunk = response.read(CHUNK_SIZE)
                if not chunk:
                    break
                file.write(chunk)
                downloaded += len(chunk)
                if total:
                    print(f"\r  {downloaded * 100 // total:3d}%", end="", flush=True)
    print()


def main() -> int:
    models_dir = Path(config.MODELS_DIR)
    models_dir.mkdir(parents=True, exist_ok=True)

    for style in style_transfer.STYLES.values():
        destination = models_dir / style.filename
        if destination.is_file():
            print(f"{style.title}: уже скачана ({destination.name})")
            continue

        print(f"{style.title}: скачиваю {style.filename}")
        try:
            download(style.url, destination)
        except Exception as error:
            destination.unlink(missing_ok=True)
            print(f"  ошибка: {error}")
            return 1

        size_mb = destination.stat().st_size / (1024 * 1024)
        print(f"  готово, {size_mb:.1f} МБ")

    print("Все модели на месте, перенос стиля доступен.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
