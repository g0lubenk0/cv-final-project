# Модели переноса стиля

В этой папке лежат ONNX-модели Fast Neural Style, которые использует операция
`style_transfer`. Сами файлы в репозиторий не попадают: их скачивает скрипт.

```bash
python download_models.py
```

| Стиль | Файл | Источник |
| --- | --- | --- |
| Candy | candy-8.onnx | [ONNX Model Zoo, candy-8](https://huggingface.co/onnxmodelzoo/candy-8) |
| Mosaic | mosaic-8.onnx | [ONNX Model Zoo, mosaic-8](https://huggingface.co/onnxmodelzoo/mosaic-8) |
| Udnie | udnie-8.onnx | [ONNX Model Zoo, udnie-8](https://huggingface.co/onnxmodelzoo/udnie-8) |

Каждая модель весит около 6,7 МБ, работает на CPU через `cv2.dnn` и допускает
изображение любого размера. На вход подаётся RGB в диапазоне 0..255, результат
обрезается по 0..255 и переводится обратно в BGR.
