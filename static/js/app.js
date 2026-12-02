"use strict";

(() => {
  const MAX_BYTES = 10 * 1024 * 1024;
  const MAX_SIDE = 1920;
  const ALLOWED_EXTENSIONS = ["jpg", "jpeg", "png", "bmp", "webp"];

  const els = {
    dropzone: document.getElementById("dropzone"),
    fileInput: document.getElementById("file-input"),
    workspace: document.getElementById("workspace"),
    canvas: document.getElementById("canvas"),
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
    filters: { invert: false, grayscale: false, brightness: 0, contrast: 1, gamma: 1 },
    renderQueued: false,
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
    state.fileName = name;

    els.workspace.hidden = false;
    els.imageInfo.textContent = `${name} · ${state.source.width}×${state.source.height} px`;

    resetFilters();
    setStatus("Изображение загружено. Примените фильтр или «умную» операцию.");
    render();
  };

  const loadFile = async (file) => {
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
      event.stopPropagation();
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
        link.download = `${state.fileName}_edited.jpg`;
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
    state.source = null;
    state.current = null;
    state.fileName = "photo";

    els.workspace.hidden = true;
    els.imageInfo.textContent = "";
    els.canvas.width = 0;
    els.canvas.height = 0;
    els.fileInput.value = "";

    resetFilters();
    setStatus("");
    hideAlert();
  });

  els.alertClose.addEventListener("click", hideAlert);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") hideAlert();
  });

  syncControls();
})();
