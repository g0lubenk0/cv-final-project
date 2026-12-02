"use strict";

(() => {
  const MAX_BYTES = 10 * 1024 * 1024;
  const MAX_SIDE = 1920;
  const REQUEST_TIMEOUT_MS = 90_000;
  const ALLOWED_EXTENSIONS = ["jpg", "jpeg", "png", "bmp", "webp"];

  const els = {
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    workspace: document.getElementById("workspace"),
    stage: document.getElementById("stage"),
    canvas: document.getElementById("canvas"),
    loading: document.getElementById("loading"),
    status: document.getElementById("status"),
    imageInfo: document.getElementById("image-info"),
    alert: document.getElementById("alert"),
    alertText: document.getElementById("alert-text"),
    alertClose: document.getElementById("alert-close"),
    download: document.getElementById("download"),
    reset: document.getElementById("reset"),
    resetFilters: document.getElementById("reset-filters"),
    brightness: document.getElementById("brightness"),
    contrast: document.getElementById("contrast"),
    gamma: document.getElementById("gamma"),
    opButtons: Array.from(document.querySelectorAll("[data-operation]")),
    styleButton: document.querySelector("[data-operation='style_transfer']"),
    styleSelect: document.getElementById("style-select"),
    toggleButtons: Array.from(document.querySelectorAll("[data-toggle]")),
    sampleButtons: Array.from(document.querySelectorAll("[data-example]")),
    sliders: [
      document.getElementById("brightness"),
      document.getElementById("contrast"),
      document.getElementById("gamma"),
    ],
  };

  const state = {
    source: null,
    current: null,
    fileName: "photo",
    lastOperation: null,
    filters: { invert: false, grayscale: false, brightness: 0, contrast: 1, gamma: 1 },
    busy: false,
    controller: null,
    renderQueued: false,
    stylesAvailable: true,
  };

  const formatBytes = (bytes) => {
    if (bytes < 1024) return `${bytes} Б`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} КБ`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;
  };

  const extensionOf = (name) => {
    const dot = name.lastIndexOf(".");
    return dot === -1 ? "" : name.slice(dot + 1).toLowerCase();
  };

  const baseName = (name) => {
    const clean = name.replace(/\.[^.]+$/, "").replace(/[^\p{L}\p{N}_-]+/gu, "_");
    return clean.slice(0, 60) || "photo";
  };

  const validateFile = (file) => {
    if (!file) return "Файл не выбран. Прикрепите изображение и попробуйте снова.";
    if (file.size === 0) return "Файл пустой. Выберите другое изображение.";
    if (file.size > MAX_BYTES) {
      return `Файл слишком большой (${formatBytes(file.size)}). Максимум: 10 МБ.`;
    }
    const ext = extensionOf(file.name || "");
    if (!ALLOWED_EXTENSIONS.includes(ext)) {
      return `Неподдерживаемый формат${ext ? ` «.${ext}»` : ""}. Разрешены JPG, PNG, BMP и WebP.`;
    }
    if (file.type && !file.type.startsWith("image/")) {
      return "Этот файл не является изображением. Разрешены JPG, PNG, BMP и WebP.";
    }
    return null;
  };

  const decodeImage = async (blob) => {
    try {
      return await createImageBitmap(blob, { imageOrientation: "from-image" });
    } catch {
      return await createImageBitmap(blob);
    }
  };

  const showAlert = (message) => {
    els.alertText.textContent = message;
    els.alert.hidden = false;
    els.alert.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };

  const hideAlert = () => {
    els.alert.hidden = true;
    els.alertText.textContent = "";
  };

  const setStatus = (...chunks) => {
    els.status.replaceChildren();
    chunks.filter(Boolean).forEach((chunk, index) => {
      if (index > 0) els.status.append(" · ");
      if (typeof chunk === "string") {
        els.status.append(chunk);
      } else {
        const strong = document.createElement("strong");
        strong.textContent = chunk.strong;
        els.status.append(strong);
      }
    });
  };

  const syncStyleControls = () => {
    if (!els.styleButton || !els.styleSelect) return;
    const disabled = state.busy || !state.stylesAvailable;
    els.styleButton.disabled = disabled;
    els.styleSelect.disabled = disabled;
  };

  const setBusy = (busy) => {
    state.busy = busy;
    els.loading.hidden = !busy;
    els.stage.setAttribute("aria-busy", String(busy));

    const controls = [
      els.download,
      els.resetFilters,
      ...els.opButtons,
      ...els.toggleButtons,
      ...els.sliders,
    ];
    controls.forEach((control) => {
      control.disabled = busy;
    });

    syncStyleControls();
  };

  const loadStyles = async () => {
    if (!els.styleSelect || !els.styleButton) return;
    try {
      const response = await fetch("/api/operations");
      if (!response.ok) return;

      const data = await response.json();
      const styles = Array.isArray(data.styles) ? data.styles : [];
      if (!styles.length) return;

      const current = els.styleSelect.value;
      els.styleSelect.replaceChildren();

      styles.forEach((style) => {
        const option = document.createElement("option");
        option.value = style.name;
        option.textContent = style.available ? style.title : `${style.title} (модель не скачана)`;
        option.disabled = !style.available;
        els.styleSelect.append(option);
      });

      const available = styles.filter((style) => style.available);
      state.stylesAvailable = available.length > 0;

      if (state.stylesAvailable) {
        const known = available.some((style) => style.name === current);
        els.styleSelect.value = known ? current : available[0].name;
        els.styleButton.title = "";
      } else {
        els.styleButton.title = "Модели стиля не скачаны. Выполните: python download_models.py";
      }

      syncStyleControls();
    } catch {
      return;
    }
  };

  const hasFilters = () =>
    state.filters.invert ||
    state.filters.grayscale ||
    state.filters.brightness !== 0 ||
    state.filters.contrast !== 1 ||
    state.filters.gamma !== 1;

  const buildLut = ({ brightness, contrast, gamma }) => {
    const lut = new Uint8Array(256);
    const shift = brightness / 100;
    for (let i = 0; i < 256; i += 1) {
      let value = i / 255;
      if (gamma !== 1) value = Math.pow(value, 1 / gamma);
      value = (value - 0.5) * contrast + 0.5 + shift;
      lut[i] = Math.max(0, Math.min(255, Math.round(value * 255)));
    }
    return lut;
  };

  const applyFilters = (pixels) => {
    const { invert, grayscale } = state.filters;
    const lut = buildLut(state.filters);

    for (let i = 0; i < pixels.length; i += 4) {
      let r = lut[pixels[i]];
      let g = lut[pixels[i + 1]];
      let b = lut[pixels[i + 2]];

      if (grayscale) {
        const gray = 0.299 * r + 0.587 * g + 0.114 * b;
        r = g = b = gray;
      }
      if (invert) {
        r = 255 - r;
        g = 255 - g;
        b = 255 - b;
      }

      pixels[i] = r;
      pixels[i + 1] = g;
      pixels[i + 2] = b;
    }
  };

  const render = () => {
    const image = state.current;
    if (!image) return;

    const { width, height } = image;
    if (els.canvas.width !== width) els.canvas.width = width;
    if (els.canvas.height !== height) els.canvas.height = height;

    const context = els.canvas.getContext("2d", { willReadFrequently: true });
    context.drawImage(image, 0, 0, width, height);

    if (hasFilters()) {
      const frame = context.getImageData(0, 0, width, height);
      applyFilters(frame.data);
      context.putImageData(frame, 0, 0);
    }
  };

  const scheduleRender = () => {
    if (state.renderQueued) return;
    state.renderQueued = true;
    requestAnimationFrame(() => {
      state.renderQueued = false;
      render();
    });
  };

  const syncControls = () => {
    const { invert, grayscale, brightness, contrast, gamma } = state.filters;

    els.toggleButtons.forEach((button) => {
      const isActive = button.dataset.toggle === "invert" ? invert : grayscale;
      button.setAttribute("aria-pressed", String(isActive));
    });

    els.brightness.value = String(brightness);
    els.brightness.nextElementSibling.value = String(brightness);

    els.contrast.value = String(Math.round(contrast * 100));
    els.contrast.nextElementSibling.value = `${Math.round(contrast * 100)} %`;

    els.gamma.value = String(Math.round(gamma * 100));
    els.gamma.nextElementSibling.value = gamma.toFixed(2);
  };

  const resetFilters = () => {
    state.filters = { invert: false, grayscale: false, brightness: 0, contrast: 1, gamma: 1 };
    syncControls();
    scheduleRender();
  };

  els.toggleButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const key = button.dataset.toggle;
      state.filters[key] = !state.filters[key];
      syncControls();
      scheduleRender();
    });
  });

  els.brightness.addEventListener("input", () => {
    state.filters.brightness = Number(els.brightness.value);
    els.brightness.nextElementSibling.value = els.brightness.value;
    scheduleRender();
  });

  els.contrast.addEventListener("input", () => {
    state.filters.contrast = Number(els.contrast.value) / 100;
    els.contrast.nextElementSibling.value = `${els.contrast.value} %`;
    scheduleRender();
  });

  els.gamma.addEventListener("input", () => {
    state.filters.gamma = Number(els.gamma.value) / 100;
    els.gamma.nextElementSibling.value = state.filters.gamma.toFixed(2);
    scheduleRender();
  });

  const fitToLimit = (bitmap) => {
    const longest = Math.max(bitmap.width, bitmap.height);
    if (longest <= MAX_SIDE) return bitmap;

    const scale = MAX_SIDE / longest;
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const context = canvas.getContext("2d");
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    return canvas;
  };

  const setSource = (bitmap, name) => {
    state.source = fitToLimit(bitmap);
    state.current = state.source;
    state.lastOperation = null;
    state.fileName = name;

    els.workspace.hidden = false;
    els.imageInfo.textContent = `${name} · ${state.source.width}×${state.source.height} px`;

    resetFilters();
    setStatus("Изображение загружено. Примените фильтр или «умную» операцию.");
    render();
  };

  const loadFile = async (file) => {
    if (state.busy) return;

    const problem = validateFile(file);
    if (problem) {
      showAlert(problem);
      return;
    }

    hideAlert();
    try {
      const bitmap = await decodeImage(file);
      if (!bitmap.width || !bitmap.height) throw new Error("empty image");
      setSource(bitmap, baseName(file.name || "photo"));
    } catch {
      showAlert(
        "Не удалось открыть изображение: файл повреждён или браузер не поддерживает такой формат. Проверьте, что это JPG, PNG, BMP или WebP."
      );
    }
  };

  els.dropzone.addEventListener("click", () => els.fileInput.click());

  els.dropzone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      els.fileInput.click();
    }
  });

  els.fileInput.addEventListener("change", () => {
    const file = els.fileInput.files && els.fileInput.files[0];
    if (file) loadFile(file);
    els.fileInput.value = "";
  });

  ["dragenter", "dragover"].forEach((type) => {
    els.dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      event.stopPropagation();
      els.dropzone.classList.add("is-dragover");
    });
  });

  ["dragleave", "dragend"].forEach((type) => {
    els.dropzone.addEventListener(type, (event) => {
      event.preventDefault();
      els.dropzone.classList.remove("is-dragover");
    });
  });

  els.dropzone.addEventListener("drop", (event) => {
    event.preventDefault();
    event.stopPropagation();
    els.dropzone.classList.remove("is-dragover");
    const file = event.dataTransfer?.files?.[0];
    if (file) loadFile(file);
  });

  ["dragover", "drop"].forEach((type) => {
    window.addEventListener(type, (event) => event.preventDefault());
  });

  const loadExample = async (name) => {
    if (state.busy) return;
    hideAlert();
    setStatus("Загружаем пример…");
    try {
      const response = await fetch(`/examples/${encodeURIComponent(name)}`);
      if (!response.ok) throw new Error("sample");
      const blob = await response.blob();
      const bitmap = await decodeImage(blob);
      setSource(bitmap, baseName(name));
    } catch {
      setStatus("");
      showAlert("Не удалось загрузить пример. Проверьте, что папка examples на месте и сервер запущен.");
    }
  };

  els.sampleButtons.forEach((button) => {
    button.addEventListener("click", () => loadExample(button.dataset.example));
  });

  const sourceToBlob = (image) =>
    new Promise((resolve, reject) => {
      const canvas = document.createElement("canvas");
      canvas.width = image.width;
      canvas.height = image.height;
      canvas.getContext("2d").drawImage(image, 0, 0);
      canvas.toBlob(
        (blob) => (blob ? resolve(blob) : reject(new Error("toBlob"))),
        "image/jpeg",
        0.92
      );
    });

  const readErrorMessage = async (response) => {
    try {
      const data = await response.json();
      if (data && typeof data.error === "string") return data.error;
    } catch {
      return `Сервер вернул ошибку ${response.status} ${response.statusText || ""}`.trim() + ".";
    }
  };

  const updateStatusFromHeaders = (headers, operation) => {
    const chunks = [];

    const faces = headers.get("X-Faces");
    if (faces !== null) {
      chunks.push(
        faces === "0"
          ? { strong: "Лица не найдены" }
          : { strong: `Найдено лиц: ${faces}` }
      );
      if (faces === "0") chunks.push("попробуйте фото с фронтальным лицом");
    }

    const density = headers.get("X-Edge-Density");
    if (density !== null) {
      chunks.push({ strong: `Контуры: ${density} %` });
      chunks.push("доля пикселей-границ");
    }

    if (operation === "denoise") {
      chunks.push({ strong: "Шумоподавление" });
      chunks.push("медианный + билатеральный фильтр");
    }

    const style = headers.get("X-Style");
    if (style) {
      chunks.push({ strong: `Стиль: ${style}` });
      chunks.push("Fast Neural Style");
    }

    const elapsed = headers.get("X-Elapsed-Ms");
    if (elapsed) chunks.push(`${Math.round(Number(elapsed))} мс`);

    if (headers.get("X-Scaled") === "1") chunks.push("уменьшено до 1920 px");

    setStatus(...chunks);
  };

  const runOperation = async (operation) => {
    if (state.busy || !state.source) return;

    setBusy(true);
    hideAlert();
    setStatus("Отправляем изображение на сервер…");

    let timeoutId = null;
    try {
      const blob = await sourceToBlob(state.source);
      const form = new FormData();
      form.append("operation", operation);
      form.append("image", blob, `${state.fileName}.jpg`);
      if (operation === "style_transfer") {
        form.append("style", els.styleSelect.value);
      }

      state.controller = new AbortController();
      timeoutId = setTimeout(() => state.controller.abort(), REQUEST_TIMEOUT_MS);

      const response = await fetch("/api/process", {
        method: "POST",
        body: form,
        signal: state.controller.signal,
      });

      if (!response.ok) {
        throw new Error(await readErrorMessage(response));
      }

      const bitmap = await decodeImage(await response.blob());
      state.current = bitmap;
      state.lastOperation = operation;

      els.imageInfo.textContent = `${state.fileName} · ${bitmap.width}×${bitmap.height} px`;
      render();
      updateStatusFromHeaders(response.headers, operation);
    } catch (error) {
      if (error.name === "AbortError") {
        showAlert(
          "Сервер не ответил за 90 секунд. Проверьте, что он запущен, и попробуйте ещё раз."
        );
      } else if (error instanceof TypeError) {
        showAlert(
          "Сервер недоступен. Запустите его командой «python app.py» и повторите попытку."
        );
      } else if (error instanceof Error && error.message) {
        showAlert(error.message);
      } else {
        showAlert("Не удалось выполнить операцию. Попробуйте ещё раз.");
      }
      setStatus("");
    } finally {
      if (timeoutId) clearTimeout(timeoutId);
      state.controller = null;
      setBusy(false);
    }
  };

  els.opButtons.forEach((button) => {
    button.addEventListener("click", () => runOperation(button.dataset.operation));
  });

  els.download.addEventListener("click", () => {
    if (!state.current) return;
    els.canvas.toBlob(
      (blob) => {
        if (!blob) {
          showAlert("Не удалось подготовить файл для скачивания. Попробуйте ещё раз.");
          return;
        }
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = `${state.fileName}_${state.lastOperation || "edited"}.jpg`;
        document.body.append(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(link.href), 5000);
      },
      "image/jpeg",
      0.92
    );
  });

  els.resetFilters.addEventListener("click", () => {
    resetFilters();
    setStatus("Фильтры сброшены.");
  });

  els.reset.addEventListener("click", () => {
    if (state.controller) state.controller.abort();
    state.source = null;
    state.current = null;
    state.lastOperation = null;
    state.fileName = "photo";

    els.workspace.hidden = true;
    els.imageInfo.textContent = "";
    els.canvas.width = 0;
    els.canvas.height = 0;
    els.fileInput.value = "";

    resetFilters();
    setStatus("");
    hideAlert();
    setBusy(false);
  });

  els.alertClose.addEventListener("click", hideAlert);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") hideAlert();
  });

  syncControls();
  setBusy(false);

  const params = new URLSearchParams(window.location.search);
  const requestedExample = params.get("example");
  const requestedOperation = params.get("operation");
  const requestedStyle = params.get("style");

  loadStyles().then(() => {
    if (requestedStyle) {
      const option = Array.from(els.styleSelect.options).find(
        (item) => item.value === requestedStyle && !item.disabled
      );
      if (option) els.styleSelect.value = requestedStyle;
    }

    if (requestedExample) {
      loadExample(requestedExample).then(() => {
        const known = els.opButtons.some(
          (button) => button.dataset.operation === requestedOperation
        );
        if (requestedOperation && known) runOperation(requestedOperation);
      });
    }
  });
})();
