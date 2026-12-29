/* Viewer PDF.js locale (Apache 2.0, 100% offline) con manina ✋, zoom Ctrl+rotella, rotazione ↻ 90° e cleanup sicuro */

import { esc } from "./ui_helpers.js";

let currentPdfDoc = null;
let currentScale = 1.15;
let currentRotation = 0;
let currentUrl = "";
let currentPageNum = 1;
let renderToken = 0;
let pdfjsLib = null;
let viewerAbortController = null;

async function ensurePdfJsLoaded() {
  if (pdfjsLib) return pdfjsLib;
  try {
    const mod = await import("/static/vendor/pdfjs/pdf.min.mjs");
    if (mod && mod.getDocument) {
      mod.GlobalWorkerOptions.workerSrc = "/static/vendor/pdfjs/pdf.worker.min.mjs";
      pdfjsLib = mod;
      return pdfjsLib;
    }
  } catch {
    pdfjsLib = null;
  }
  return null;
}

export function unmountPdfViewer() {
  renderToken += 1;
  if (viewerAbortController) {
    viewerAbortController.abort();
    viewerAbortController = null;
  }
  if (currentPdfDoc && typeof currentPdfDoc.destroy === "function") {
    try {
      currentPdfDoc.destroy();
    } catch {
      // Ignora errori di chiusura worker
    }
  }
  currentPdfDoc = null;
}

function updateToolbarLabels(container) {
  const zoomEl = container.querySelector("[data-pdf-zoom]");
  if (zoomEl) zoomEl.textContent = `${Math.round(currentScale * 100)}%`;
  const pageEl = container.querySelector("[data-pdf-pages]");
  if (pageEl) {
    if (currentPdfDoc) {
      const total = currentPdfDoc.numPages;
      const cur = Math.max(1, Math.min(total, currentPageNum || 1));
      pageEl.textContent = `${cur}/${total} pag.`;
    } else {
      pageEl.textContent = "—";
    }
  }
}

function syncCurrentPageFromScroll(viewport, container) {
  if (!viewport || !currentPdfDoc) return;
  const canvases = viewport.querySelectorAll("canvas[data-page-num]");
  if (!canvases.length) return;
  const vpTop = viewport.getBoundingClientRect().top + 24;
  let bestPage = 1;
  let bestDist = Infinity;
  for (const c of canvases) {
    const rect = c.getBoundingClientRect();
    const visible = rect.bottom > vpTop;
    const dist = Math.abs(rect.top - vpTop);
    if (visible && dist < bestDist) {
      bestDist = dist;
      bestPage = Number(c.dataset.pageNum) || 1;
    }
  }
  if (bestPage !== currentPageNum) {
    currentPageNum = bestPage;
    updateToolbarLabels(container);
  }
}

async function renderAllPages(viewport, container) {
  const token = ++renderToken;
  if (!currentPdfDoc || !viewport) return;
  viewport.innerHTML = "";
  const numPages = currentPdfDoc.numPages;
  updateToolbarLabels(container);
  for (let p = 1; p <= numPages; p += 1) {
    if (token !== renderToken) return;
    const page = await currentPdfDoc.getPage(p);
    if (token !== renderToken) return;
    const vp = page.getViewport({ scale: currentScale, rotation: currentRotation });
    const canvas = document.createElement("canvas");
    canvas.className = "pdf-canvas-page";
    canvas.dataset.pageNum = String(p);
    canvas.width = Math.floor(vp.width);
    canvas.height = Math.floor(vp.height);
    const ctx2d = canvas.getContext("2d");
    viewport.appendChild(canvas);
    await page.render({ canvasContext: ctx2d, viewport: vp }).promise;
  }
}

export async function mountPdfViewer(container, url, { onClose, onExtractPages } = {}) {
  if (!container) return;
  unmountPdfViewer();
  viewerAbortController = new AbortController();
  const signal = viewerAbortController.signal;

  currentUrl = url;
  currentRotation = 0;
  currentPageNum = 1;

  container.innerHTML = `
    <div class="pdf-toolbar">
      <div class="pdf-toolbar-group">
        <span class="hint" data-pdf-pages style="white-space:nowrap;font-weight:700;min-width:52px;" title="Pagina corrente / pagine totali">—</span>
        <span class="pdf-toolbar-sep"></span>
        <button type="button" class="sm icon-btn" data-pdf-action="zoom-out" title="Riduci zoom" aria-label="Riduci zoom">−</button>
        <span class="hint" data-pdf-zoom style="min-width:38px;text-align:center;">${Math.round(currentScale * 100)}%</span>
        <button type="button" class="sm icon-btn" data-pdf-action="zoom-in" title="Aumenta zoom" aria-label="Aumenta zoom">+</button>
        <span class="pdf-toolbar-sep"></span>
        <button type="button" class="sm icon-btn" data-pdf-action="rotate" title="Ruota foglio di 90°" aria-label="Ruota foglio di 90 gradi">↻</button>
        <span class="hint icon-btn" title="Trascina col clic sinistro per spostare il foglio" aria-label="Modalità manina">✋</span>
      </div>
      <div class="pdf-toolbar-group">
        <label for="jumpPdfPageInput" class="hint" style="white-space:nowrap;cursor:pointer;" title="Vai alla pagina del PDF">🔍 Pag.</label>
        <input class="pdf-jump-input" id="jumpPdfPageInput" type="number" min="1" placeholder="1" title="Inserisci numero pagina e premi Invio" aria-label="Vai alla pagina" />
        <span class="pdf-toolbar-sep"></span>
        <input class="pdf-pages-input" id="extractPagesInput" placeholder="Es. 1,2" title="Numeri di pagina da estrarre dal PDF (es. 1,2)" aria-label="Pagine da estrarre" />
        <button type="button" id="btnExtractPages" class="sm icon-btn" title="Estrai solo le pagine indicate (es. 1,2)" aria-label="Estrai pagine">✂️</button>
        <button type="button" class="sm icon-btn" data-pdf-action="close" title="Chiudi pannello PDF" aria-label="Chiudi pannello PDF">✕</button>
      </div>
    </div>
    <div class="pdf-viewport" data-pdf-viewport>
      <div class="hint" style="padding:18px;">Caricamento anteprima PDF...</div>
    </div>
  `;

  const viewport = container.querySelector("[data-pdf-viewport]");
  container.querySelector("#jumpPdfPageInput")?.addEventListener("keydown", (e) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const n = parseInt(e.target.value, 10);
    if (!Number.isFinite(n) || n < 1) return;
    const target = viewport?.querySelector(`canvas[data-page-num="${n}"]`);
    if (target) {
      currentPageNum = n;
      updateToolbarLabels(container);
      target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, { signal });
  viewport?.addEventListener("scroll", () => syncCurrentPageFromScroll(viewport, container), { passive: true, signal });
  container.querySelector('[data-pdf-action="close"]')?.addEventListener("click", () => {
    if (typeof onClose === "function") onClose();
  }, { signal });
  container.querySelector("#btnExtractPages")?.addEventListener("click", () => {
    if (typeof onExtractPages === "function") onExtractPages();
  }, { signal });

  const lib = await ensurePdfJsLoaded();
  if (signal.aborted) return;

  if (!lib) {
    viewport.style.padding = "0";
    viewport.style.cursor = "default";
    viewport.innerHTML = `<iframe id="sidePdfFrame" title="Anteprima PDF" src="${esc(url)}"></iframe>`;
    return;
  }

  try {
    const loadedDoc = await lib.getDocument({ url }).promise;
    if (signal.aborted) {
      if (loadedDoc && typeof loadedDoc.destroy === "function") loadedDoc.destroy();
      return;
    }
    currentPdfDoc = loadedDoc;
    await renderAllPages(viewport, container);
  } catch (err) {
    if (signal.aborted) return;
    viewport.innerHTML = `<div class="alert-note critical" style="margin:10px;">Impossibile aprire l'anteprima PDF: ${esc(err?.message || err)}</div>`;
    return;
  }

  const doZoom = async (delta) => {
    currentScale = Math.max(0.5, Math.min(3.5, +(currentScale + delta).toFixed(2)));
    await renderAllPages(viewport, container);
  };

  container.querySelector('[data-pdf-action="zoom-in"]')?.addEventListener("click", () => doZoom(0.2), { signal });
  container.querySelector('[data-pdf-action="zoom-out"]')?.addEventListener("click", () => doZoom(-0.2), { signal });
  container.querySelector('[data-pdf-action="rotate"]')?.addEventListener("click", async () => {
    currentRotation = (currentRotation + 90) % 360;
    await renderAllPages(viewport, container);
  }, { signal });

  viewport.addEventListener("wheel", (e) => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault();
    doZoom(e.deltaY < 0 ? 0.15 : -0.15);
  }, { passive: false, signal });

  let dragging = false;
  let startX = 0;
  let startY = 0;
  let scrollLeft0 = 0;
  let scrollTop0 = 0;

  viewport.addEventListener("mousedown", (e) => {
    if (e.button !== 0) return;
    dragging = true;
    startX = e.clientX;
    startY = e.clientY;
    scrollLeft0 = viewport.scrollLeft;
    scrollTop0 = viewport.scrollTop;
    viewport.classList.add("grabbing");
  }, { signal });
  window.addEventListener("mousemove", (e) => {
    if (!dragging) return;
    viewport.scrollLeft = scrollLeft0 - (e.clientX - startX);
    viewport.scrollTop = scrollTop0 - (e.clientY - startY);
  }, { signal });
  window.addEventListener("mouseup", () => {
    if (!dragging) return;
    dragging = false;
    viewport.classList.remove("grabbing");
  }, { signal });
}

export async function reloadPdfViewer(container, url) {
  if (!container) return;
  const freshUrl = `${url}${url.includes("?") ? "&" : "?"}t=${Date.now()}`;
  const lib = await ensurePdfJsLoaded();
  if (!lib) {
    const frame = container.querySelector("#sidePdfFrame");
    if (frame) frame.src = freshUrl;
    return;
  }
  const viewport = container.querySelector("[data-pdf-viewport]");
  if (!viewport) return;
  const myToken = ++renderToken;
  try {
    const nextDoc = await lib.getDocument({ url: freshUrl }).promise;
    if (myToken !== renderToken) {
      if (nextDoc && typeof nextDoc.destroy === "function") nextDoc.destroy();
      return;
    }
    if (currentPdfDoc && typeof currentPdfDoc.destroy === "function") {
      currentPdfDoc.destroy();
    }
    currentPdfDoc = nextDoc;
    await renderAllPages(viewport, container);
  } catch (err) {
    if (myToken !== renderToken) return;
    viewport.innerHTML = `<div class="alert-note critical" style="margin:10px;">Impossibile aggiornare l'anteprima PDF: ${esc(err?.message || err)}</div>`;
  }
}

export function getActivePdfUrl() {
  return currentUrl;
}
