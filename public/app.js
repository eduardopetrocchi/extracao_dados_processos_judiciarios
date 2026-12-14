(() => {
  const state = {
    config: null,
    selectedFile: null,
    result: null,
    isLoading: false,
  };

  const els = {
    form: document.getElementById("extract-form"),
    uploadLabel: document.getElementById("upload-label"),
    dropzone: document.getElementById("dropzone"),
    dropzoneEmpty: document.getElementById("dropzone-empty"),
    dropzoneSelected: document.getElementById("dropzone-selected"),
    fileInput: document.getElementById("pdf-input"),
    fileName: document.getElementById("file-name"),
    fileSize: document.getElementById("file-size"),
    removeFileBtn: document.getElementById("remove-file-btn"),
    providerSelect: document.getElementById("provider-select"),
    modelSelect: document.getElementById("model-select"),
    apiKeyInput: document.getElementById("api-key-input"),
    toggleKeyBtn: document.getElementById("toggle-key-btn"),
    submitBtn: document.getElementById("submit-btn"),
    submitSpinner: document.getElementById("submit-spinner"),
    submitLabel: document.getElementById("submit-label"),
    statusAlert: document.getElementById("status-alert"),
    resultEmpty: document.getElementById("result-empty"),
    resultContent: document.getElementById("result-content"),
    resultMeta: document.getElementById("result-meta"),
    downloadMdBtn: document.getElementById("download-md-btn"),
    downloadJsonBtn: document.getElementById("download-json-btn"),
    copyMdBtn: document.getElementById("copy-md-btn"),
    clearResultBtn: document.getElementById("clear-result-btn"),
    tabButtons: Array.from(document.querySelectorAll(".tab-btn")),
    tabPanels: {
      preview: document.getElementById("tab-preview"),
      raw: document.getElementById("tab-raw"),
      json: document.getElementById("tab-json"),
    },
    rawMdCode: document.getElementById("raw-md-code"),
    rawJsonCode: document.getElementById("raw-json-code"),
  };

  function formatBytes(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  }

  function showAlert(message, type = "error") {
    els.statusAlert.textContent = message;
    els.statusAlert.className = `alert alert-${type}`;
  }

  function clearAlert() {
    els.statusAlert.textContent = "";
    els.statusAlert.className = "alert hidden";
  }

  function updateSubmitState() {
    const hasFile = Boolean(state.selectedFile);
    const hasKey = Boolean(els.apiKeyInput.value.trim());
    els.submitBtn.disabled = state.isLoading || !hasFile || !hasKey;
  }

  function setLoading(loading) {
    state.isLoading = loading;
    els.submitSpinner.classList.toggle("hidden", !loading);
    els.submitLabel.textContent = loading
      ? "Lendo PDF e executando extração com IA..."
      : "Analisar processo";
    updateSubmitState();
  }

  function setSelectedFile(file) {
    clearAlert();
    if (!file) {
      state.selectedFile = null;
      els.fileInput.value = "";
      els.dropzoneEmpty.classList.remove("hidden");
      els.dropzoneSelected.classList.add("hidden");
      updateSubmitState();
      return;
    }

    if (!file.name.toLowerCase().endsWith(".pdf")) {
      showAlert("Envie um arquivo no formato PDF (.pdf).", "error");
      return;
    }

    const maxBytes = state.config?.max_upload_bytes || 4 * 1024 * 1024;
    if (file.size > maxBytes) {
      const limitMb = Math.round(maxBytes / (1024 * 1024));
      showAlert(
        `O arquivo excede o limite de ${limitMb} MB suportado pela aplicação.`,
        "error"
      );
      return;
    }

    state.selectedFile = file;
    els.fileName.textContent = file.name;
    els.fileSize.textContent = formatBytes(file.size);
    els.dropzoneEmpty.classList.add("hidden");
    els.dropzoneSelected.classList.remove("hidden");
    updateSubmitState();
  }

  function getProviderById(providerId) {
    return state.config?.providers.find((p) => p.id === providerId) || null;
  }

  function populateModels(providerId) {
    const provider = getProviderById(providerId);
    if (!provider) return;

    els.modelSelect.innerHTML = "";
    for (const model of provider.models) {
      const option = document.createElement("option");
      option.value = model.id;
      option.textContent = model.label;
      els.modelSelect.appendChild(option);
    }
    els.apiKeyInput.placeholder = provider.placeholder || "Cole sua API Key";
  }

  function renderMarkdownSafe(markdown) {
    if (window.marked && window.DOMPurify) {
      const html = window.marked.parse(markdown, { breaks: true, gfm: true });
      return window.DOMPurify.sanitize(html);
    }
    const escaped = markdown
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
    return `<pre>${escaped}</pre>`;
  }

  function renderResult(result) {
    state.result = result;
    if (!result) {
      els.resultEmpty.classList.remove("hidden");
      els.resultContent.classList.add("hidden");
      return;
    }

    const providerLabel = getProviderById(result.provider)?.label || result.provider;
    els.resultMeta.innerHTML = "";
    const metaItems = [
      ["Arquivo gerado: ", result.filename],
      [" • Provedor: ", providerLabel],
      [" • Modelo: ", result.model],
    ];
    for (const [label, value] of metaItems) {
      els.resultMeta.appendChild(document.createTextNode(label));
      const code = document.createElement("code");
      code.textContent = value;
      els.resultMeta.appendChild(code);
    }

    els.tabPanels.preview.innerHTML = renderMarkdownSafe(result.markdown || "");
    els.rawMdCode.textContent = result.markdown || "";
    els.rawJsonCode.textContent = JSON.stringify(result.dados || {}, null, 2);

    els.resultEmpty.classList.add("hidden");
    els.resultContent.classList.remove("hidden");
    switchTab("preview");
  }

  function switchTab(tabName) {
    for (const btn of els.tabButtons) {
      const isActive = btn.dataset.tab === tabName;
      btn.classList.toggle("active", isActive);
      btn.setAttribute("aria-selected", String(isActive));
    }
    for (const [key, panel] of Object.entries(els.tabPanels)) {
      panel.classList.toggle("active", key === tabName);
    }
  }

  function triggerDownload(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  async function loadConfig() {
    try {
      const res = await fetch("/api/config");
      if (!res.ok) throw new Error("Falha ao carregar configurações do servidor.");
      const data = await res.json();
      state.config = data;

      const limitMb = Math.round((data.max_upload_bytes || 4 * 1024 * 1024) / (1024 * 1024));
      els.uploadLabel.textContent = `Arquivo PDF (máx. ${limitMb} MB)`;

      els.providerSelect.innerHTML = "";
      for (const provider of data.providers) {
        const option = document.createElement("option");
        option.value = provider.id;
        option.textContent = provider.label;
        els.providerSelect.appendChild(option);
      }

      els.providerSelect.value = data.default_provider || data.providers[0]?.id || "gemini";
      populateModels(els.providerSelect.value);
    } catch (err) {
      showAlert(err.message || "Erro ao inicializar a interface.", "error");
    }
  }

  // Event listeners
  els.dropzone.addEventListener("click", (e) => {
    if (e.target === els.removeFileBtn) return;
    els.fileInput.click();
  });

  els.dropzone.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      els.fileInput.click();
    }
  });

  els.dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    els.dropzone.classList.add("drag-over");
  });

  els.dropzone.addEventListener("dragleave", () => {
    els.dropzone.classList.remove("drag-over");
  });

  els.dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    els.dropzone.classList.remove("drag-over");
    const file = e.dataTransfer?.files?.[0];
    if (file) setSelectedFile(file);
  });

  els.fileInput.addEventListener("change", () => {
    const file = els.fileInput.files?.[0];
    if (file) setSelectedFile(file);
  });

  els.removeFileBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    setSelectedFile(null);
  });

  els.providerSelect.addEventListener("change", () => {
    populateModels(els.providerSelect.value);
  });

  els.apiKeyInput.addEventListener("input", updateSubmitState);

  els.toggleKeyBtn.addEventListener("click", () => {
    const isPassword = els.apiKeyInput.type === "password";
    els.apiKeyInput.type = isPassword ? "text" : "password";
    els.toggleKeyBtn.textContent = isPassword ? "Ocultar" : "Mostrar";
    els.toggleKeyBtn.setAttribute("aria-pressed", String(isPassword));
  });

  els.tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });

  els.downloadMdBtn.addEventListener("click", () => {
    if (!state.result) return;
    triggerDownload(
      state.result.markdown,
      state.result.filename,
      "text/markdown; charset=utf-8"
    );
  });

  els.downloadJsonBtn.addEventListener("click", () => {
    if (!state.result) return;
    const baseName = state.result.filename.replace(/\.md$/i, "");
    triggerDownload(
      JSON.stringify(state.result.dados, null, 2),
      `${baseName}.json`,
      "application/json; charset=utf-8"
    );
  });

  els.copyMdBtn.addEventListener("click", async () => {
    if (!state.result) return;
    try {
      await navigator.clipboard.writeText(state.result.markdown);
      const original = els.copyMdBtn.textContent;
      els.copyMdBtn.textContent = "Copiado!";
      setTimeout(() => {
        els.copyMdBtn.textContent = original;
      }, 1800);
    } catch {
      showAlert("Não foi possível copiar para a área de transferência.", "error");
    }
  });

  els.clearResultBtn.addEventListener("click", () => {
    renderResult(null);
    clearAlert();
  });

  els.form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!state.selectedFile || !els.apiKeyInput.value.trim()) return;

    clearAlert();
    setLoading(true);

    try {
      const formData = new FormData();
      formData.append("file", state.selectedFile);
      formData.append("provider", els.providerSelect.value);
      formData.append("model", els.modelSelect.value);
      formData.append("api_key", els.apiKeyInput.value.trim());

      const response = await fetch("/api/extract", {
        method: "POST",
        body: formData,
      });

      const contentType = response.headers.get("content-type") || "";
      const payload = contentType.includes("application/json")
        ? await response.json()
        : { detail: await response.text() };

      if (!response.ok) {
        const message =
          response.status === 413
            ? "O arquivo enviado excede o limite de tamanho da Vercel (4,5 MB)."
            : payload.detail || `Erro ao processar o PDF (HTTP ${response.status}).`;
        throw new Error(message);
      }

      renderResult(payload);
      showAlert("Extração concluída com sucesso.", "success");
    } catch (err) {
      showAlert(err.message || "Erro inesperado ao processar o PDF.", "error");
    } finally {
      setLoading(false);
    }
  });

  loadConfig();
})();
