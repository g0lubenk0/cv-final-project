"""Тесты API и операций компьютерного зрения.

Запуск из корня проекта:
    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
from app import create_app
from services import cv_ops, style_transfer
from services.errors import UnknownOperationError

MEGABYTE = 1024 * 1024
MOSAIC_MODEL = Path(config.MODELS_DIR) / "mosaic-8.onnx"


def make_image(width: int = 320, height: int = 240, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, (height, width, 3), dtype=np.uint8)


def make_gradient(width: int = 3000, height: int = 2000) -> np.ndarray:
    """Плавный градиент: такой PNG весит мало, но остаётся большой по размеру."""
    x = np.linspace(0, 255, width, dtype=np.float32)
    y = np.linspace(0, 255, height, dtype=np.float32)
    grid = (x[None, :] + y[:, None]) / 2
    channels = [np.clip(grid * k, 0, 255).astype(np.uint8) for k in (1.0, 0.8, 0.6)]
    return cv2.merge(channels)


def encode_png(image: np.ndarray) -> bytes:
    ok, buffer = cv2.imencode(".png", image)
    assert ok
    return buffer.tobytes()


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = create_app()
        cls.app.config.update(TESTING=True)

    def setUp(self) -> None:
        self.client = self.app.test_client()

    def post_image(self, operation: str, data: bytes, filename: str = "photo.png"):
        return self.client.post(
            "/api/process",
            data={"operation": operation, "image": (io.BytesIO(data), filename)},
            content_type="multipart/form-data",
        )


    def test_index_page_is_served(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Умный фоторедактор", response.get_data(as_text=True))

    def test_operations_endpoint_lists_operations_and_styles(self) -> None:
        response = self.client.get("/api/operations")
        self.assertEqual(response.status_code, 200)

        payload = response.get_json()
        names = {item["name"] for item in payload["operations"]}
        self.assertEqual(names, {"detect_faces", "denoise", "find_edges", "style_transfer"})

        styles = {item["name"] for item in payload["styles"]}
        self.assertEqual(styles, {"candy", "mosaic", "udnie"})
        for style in payload["styles"]:
            self.assertIn("available", style)


    def test_each_operation_returns_jpeg_with_metadata(self) -> None:
        image = make_image()
        for operation in ("detect_faces", "denoise", "find_edges"):
            with self.subTest(operation=operation):
                response = self.post_image(operation, encode_png(image))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.mimetype, "image/jpeg")
                self.assertEqual(response.headers["X-Operation"], operation)
                self.assertIn("X-Elapsed-Ms", response.headers)

                decoded = cv2.imdecode(
                    np.frombuffer(response.data, dtype=np.uint8), cv2.IMREAD_COLOR
                )
                self.assertEqual(decoded.shape, image.shape)

    @unittest.skipUnless(MOSAIC_MODEL.is_file(), "модель mosaic-8.onnx не скачана")
    def test_style_transfer_returns_styled_image(self) -> None:
        image = make_image(width=256, height=192, seed=2)
        response = self.post_image("style_transfer", encode_png(image))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/jpeg")
        self.assertEqual(response.headers["X-Style"], "mosaic")

        decoded = cv2.imdecode(np.frombuffer(response.data, np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(decoded.shape, image.shape)

    @unittest.skipUnless(MOSAIC_MODEL.is_file(), "модель mosaic-8.onnx не скачана")
    def test_style_can_be_selected(self) -> None:
        image = make_image(width=192, height=128)
        response = self.client.post(
            "/api/process",
            data={
                "operation": "style_transfer",
                "style": "candy",
                "image": (io.BytesIO(encode_png(image)), "photo.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Style"], "candy")

    def test_face_operation_reports_faces_on_example(self) -> None:
        example = config.EXAMPLES_DIR / "portrait.jpg"
        self.assertTrue(example.exists(), "В папке examples нет portrait.jpg")

        response = self.post_image("detect_faces", example.read_bytes(), example.name)
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(int(response.headers["X-Faces"]), 1)

    def test_large_photo_is_scaled_before_processing(self) -> None:
        image = make_gradient(width=3000, height=1800)
        self.assertLess(len(encode_png(image)), config.MAX_IMAGE_BYTES)

        response = self.post_image("find_edges", encode_png(image))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["X-Scaled"], "1")

        decoded = cv2.imdecode(np.frombuffer(response.data, np.uint8), cv2.IMREAD_COLOR)
        self.assertEqual(max(decoded.shape[:2]), config.MAX_PROCESS_SIDE)

    def test_examples_are_served(self) -> None:
        response = self.client.get("/examples/portrait.jpg")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/jpeg")


    def test_unknown_operation_returns_400(self) -> None:
        response = self.post_image("make_coffee", encode_png(make_image()))
        self.assertEqual(response.status_code, 400)

        payload = response.get_json()
        self.assertEqual(payload["code"], "unknown_operation")
        self.assertIn("detect_faces", payload["error"])

    def test_missing_operation_returns_400(self) -> None:
        response = self.client.post(
            "/api/process",
            data={"image": (io.BytesIO(encode_png(make_image())), "photo.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["code"], "missing_operation")

    def test_missing_file_returns_400(self) -> None:
        response = self.client.post(
            "/api/process",
            data={"operation": "denoise"},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["code"], "invalid_upload")

    def test_wrong_extension_is_rejected(self) -> None:
        response = self.post_image("denoise", b"just text", filename="notes.txt")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Неподдерживаемый формат", response.get_json()["error"])

    def test_broken_image_is_rejected(self) -> None:
        response = self.post_image("denoise", b"definitely not a jpeg", filename="photo.jpg")
        self.assertEqual(response.status_code, 400)
        self.assertIn("Не удалось прочитать изображение", response.get_json()["error"])

    def test_too_large_file_returns_413(self) -> None:
        oversized = b"\x00" * (config.MAX_IMAGE_BYTES + 64 * 1024)
        response = self.post_image("denoise", oversized, filename="huge.jpg")
        self.assertEqual(response.status_code, 413)
        self.assertEqual(response.get_json()["code"], "file_too_large")

    def test_unknown_route_returns_json_404(self) -> None:
        response = self.client.get("/no-such-page")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["code"], "not_found")

    def test_unknown_style_returns_400(self) -> None:
        response = self.client.post(
            "/api/process",
            data={
                "operation": "style_transfer",
                "style": "van_gogh",
                "image": (io.BytesIO(encode_png(make_image())), "photo.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 400)
        payload = response.get_json()
        self.assertEqual(payload["code"], "unknown_style")
        self.assertIn("mosaic", payload["error"])

    def test_missing_style_model_returns_503(self) -> None:
        with tempfile.TemporaryDirectory() as empty_dir:
            with mock.patch.object(config, "MODELS_DIR", Path(empty_dir)):
                self.assertFalse(style_transfer.is_available("mosaic"))
                response = self.client.post(
                    "/api/process",
                    data={
                        "operation": "style_transfer",
                        "style": "mosaic",
                        "image": (io.BytesIO(encode_png(make_image())), "photo.png"),
                    },
                    content_type="multipart/form-data",
                )

        self.assertEqual(response.status_code, 503)
        payload = response.get_json()
        self.assertEqual(payload["code"], "model_missing")
        self.assertIn("download_models.py", payload["error"])


    def test_denoise_reduces_high_frequency_noise(self) -> None:
        rng = np.random.default_rng(11)
        clean = cv2.GaussianBlur(make_image(400, 300, seed=5), (0, 0), 3)
        noisy = np.clip(
            clean.astype(np.float32) + rng.normal(0, 22, clean.shape).astype(np.float32), 0, 255
        ).astype(np.uint8)

        def high_frequency(image: np.ndarray) -> float:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
            return float(np.std(gray - cv2.GaussianBlur(gray, (5, 5), 0)))

        denoised, meta = cv_ops.run_operation("denoise", noisy)
        self.assertLess(high_frequency(denoised), high_frequency(noisy) / 2)
        self.assertEqual(meta["operation"], "denoise")

    def test_edges_detector_marks_contours(self) -> None:
        image = np.full((200, 300, 3), 255, dtype=np.uint8)
        cv2.rectangle(image, (40, 40), (260, 160), (0, 0, 0), 4)

        result, meta = cv_ops.run_operation("find_edges", image)
        self.assertGreater(meta["edge_density"], 0.0)
        self.assertGreater(int(np.count_nonzero(result - image)), 0)

    def test_unknown_operation_raises(self) -> None:
        with self.assertRaises(UnknownOperationError):
            cv_ops.run_operation("nope", make_image())


if __name__ == "__main__":
    unittest.main()
