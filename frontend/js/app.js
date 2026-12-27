/* Controller principale dell'app multi-finestra: routing URL, sidebar, BroadcastChannel, drag&drop e polling */

import { apiJson, apiPostJson } from "./api.js";
import { parseRoute } from "./router.js";
import {
  DENSITY_KEY,
  FONT_KEY,
  THEME_KEY,
  applyFontSize,
  applyTableDensity,
  applyTheme,
  initGlobalModals,
  showConfirm,
  toast,
  updateActivityBanner,
} from "./ui_helpers.js";
import { renderDocumentDetailView } from "./views/document_detail_view.js";
import { loadDocumentsTable, renderDocumentsView, updateDocumentsKpi } from "./views/documents_view.js";
import { handleBatchUpload, refreshInboxQueue, renderInboxView } from "./views/inbox_view.js";
import { loadReconcile, renderReconcileView } from "./views/reconcile_view.js";
import { loadRulesTable, loadTemplatesTable, renderRulesView, renderTemplatesView } from "./views/rules_templates_view.js";
import { renderSettingsView } from "./views/settings_view.js";
import { onSyncEvent, openInNewWindow } from "./window_sync.js";

let currentRoute = null;
let lastQueueSignature = "";
let wasActivityVisible = false;
const ctx = {
  lastStatus: null,
  navigate,
  refreshStatus,
  bindNavLinks,
};

function highlightSidebar(navPath) {
  document.querySelectorAll(".sidebar-nav .nav-item[data-route]").forEach((el) => {
    el.classList.toggle("active", el.dataset.route === navPath);
  });
}

async function renderCurrentRoute() {
  const root = document.getElementById("viewRoot");
  if (!root) return;
  currentRoute = parseRoute(window.location.pathname);
  highlightSidebar(currentRoute.navPath);
  document.title = `${currentRoute.title} — Archivio Documenti Pro`;

  if (currentRoute.name === "inbox") {
    await renderInboxView(root, ctx);
  } else if (currentRoute.name === "document_detail") {
    await renderDocumentDetailView(root, currentRoute.params.docId, ctx);
  } else if (currentRoute.name === "reconcile") {
    await renderReconcileView(root, ctx);
  } else if (currentRoute.name === "templates") {
    await renderTemplatesView(root);
  } else if (currentRoute.name === "rules") {
    await renderRulesView(root);
  } else if (currentRoute.name === "settings") {
    await renderSettingsView(root, ctx);
  } else {
    await renderDocumentsView(root, ctx);
  }
}

export function navigate(path) {
  const target = path.startsWith("/") ? path : `/${path}`;
  if (window.location.pathname !== target) {
    window.history.pushState({}, "", target);
  }
  renderCurrentRoute();
}

export function bindNavLinks(scope = document) {
  scope.querySelectorAll("a[data-nav]").forEach((a) => {
    if (a.dataset.navBound === "1") return;
    a.dataset.navBound = "1";
    a.addEventListener("click", (e) => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1) return;
      e.preventDefault();
      navigate(a.dataset.nav);
    });
  });
}

export async function refreshStatus() {
  try {
    const d = await apiJson("/api/status");
    ctx.lastStatus = d;

    const verEl = document.getElementById("appVersionBadge");
    if (verEl) verEl.textContent = `v${d.version || "0.1.0"}`;

    const pill = document.getElementById("connStatusPill");
    if (pill) {
      pill.textContent = `API: ${d.api_key_source || "NONE"}`;
      pill.className = "conn-pill ok";
    }

    const qCounts = d.queue_counts || {};
    const qActive = (qCounts.in_coda || 0) + (qCounts.in_elaborazione || 0);
    const qBadge = document.getElementById("badgeQueue");
    if (qBadge) {
      qBadge.textContent = String(qActive);
      qBadge.classList.toggle("hidden", qActive === 0);
    }

    const dBadge = document.getElementById("badgeDocs");
    if (dBadge) dBadge.textContent = String(d.counts?.total ?? 0);

    const syncDot = document.getElementById("syncStatusDot");
    const syncBar = document.getElementById("syncAlertBar");
    const syncText = document.getElementById("syncAlertText");
    const st = d.sync_status || {};
    if (syncDot) {
      if (!st.configured) {
        syncDot.textContent = "Sync: OFF";
        syncDot.className = "sync-dot";
      } else if (st.remote_schema_newer || !st.checksum_valid || st.conflict_risk) {
        syncDot.textContent = "Sync: ⚠️";
        syncDot.className = "sync-dot err";
      } else if (st.remote_newer) {
        syncDot.textContent = "Sync: Nuovo";
        syncDot.className = "sync-dot warn";
      } else {
        syncDot.textContent = "Sync: OK";
        syncDot.className = "sync-dot ok";
      }
    }
    if (syncBar && syncText) {
      const showAlert = Boolean(st.configured && (st.remote_newer || st.remote_schema_newer || st.conflict_risk));
      syncBar.classList.toggle("hidden", !showAlert);
      if (showAlert) syncText.textContent = `🔄 ${st.message || "Aggiornamento Sync disponibile"}`;
    }

    const qSig = JSON.stringify([
      qCounts.in_coda || 0,
      qCounts.in_elaborazione || 0,
      qCounts.completati || 0,
      qCounts.duplicati || 0,
      qCounts.scartati_locali || 0,
      qCounts.errori || 0,
      Boolean(d.worker_running),
    ]);
    const queueChanged = Boolean(lastQueueSignature && qSig !== lastQueueSignature);
    lastQueueSignature = qSig;

    if (d.activity?.active) {
      updateActivityBanner(d.activity.phase, d.activity.message, d.activity.progress, true);
      wasActivityVisible = true;
    } else if (wasActivityVisible || !document.getElementById("activityBanner")?.classList.contains("hidden")) {
      updateActivityBanner("PRONTO", "", 0, false);
      wasActivityVisible = false;
    }
    if (currentRoute?.name === "documents") updateDocumentsKpi(d);
    if (currentRoute?.name === "inbox" && (qActive > 0 || d.activity?.active || queueChanged)) {
      await refreshInboxQueue(ctx);
    }
  } catch {
    const pill = document.getElementById("connStatusPill");
    if (pill) {
      pill.textContent = "API: OFFLINE";
      pill.className = "conn-pill err";
    }
  }
}

function initSidebarAndGlobals() {
  initGlobalModals();
  bindNavLinks(document);

  document.querySelectorAll("[data-popout]").forEach((btn) => {
    btn.addEventListener("click", () => openInNewWindow(btn.dataset.popout));
  });

  document.getElementById("btnQuickExcel")?.addEventListener("click", () => {
    window.location.href = "/api/export/excel";
  });

  document.getElementById("btnThemeToggle")?.addEventListener("click", () => {
    const next = document.body.classList.contains("theme-light") ? "dark" : "light";
    applyTheme(next, true);
  });

  document.getElementById("btnShutdown")?.addEventListener("click", async () => {
    const ok = await showConfirm("Arresto server", "Arrestare il server locale di Archivio Documenti Pro?");
    if (!ok) return;
    await apiPostJson("/api/shutdown");
    toast("Arresto server in corso...");
  });

  window.addEventListener("popstate", () => renderCurrentRoute());

  // Drag & drop globale multi-file da qualsiasi finestra
  window.addEventListener("dragover", (e) => {
    e.preventDefault();
    document.getElementById("dragOverlay")?.classList.add("active");
  });
  window.addEventListener("dragleave", (e) => {
    if (e.relatedTarget === null) document.getElementById("dragOverlay")?.classList.remove("active");
  });
  window.addEventListener("drop", async (e) => {
    e.preventDefault();
    document.getElementById("dragOverlay")?.classList.remove("active");
    const files = Array.from(e.dataTransfer?.files || []).filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (!files.length) return;
    if (currentRoute?.name !== "inbox") navigate("/ingresso");
    await handleBatchUpload(files, ctx);
  });

  // Sincronizzazione automatica in tempo reale tra tutte le finestre aperte (BroadcastChannel)
  onSyncEvent(async (msg) => {
    if (msg.type === "THEME_CHANGED") applyTheme(msg.payload?.mode || "dark", false);
    if (msg.type === "FONT_CHANGED") applyFontSize(msg.payload?.preset || "normal", false);
    if (msg.type === "DENSITY_CHANGED") applyTableDensity(msg.payload?.density || "normal", false);
    if (msg.type === "DOC_UPDATED" || msg.type === "DOC_DELETED" || msg.type === "SYNC_COMPLETED") {
      await refreshStatus();
      if (currentRoute?.name === "documents") await loadDocumentsTable(ctx);
      if (currentRoute?.name === "reconcile") await loadReconcile(ctx);
    }
    if (msg.type === "QUEUE_UPDATED") {
      await refreshStatus();
      if (currentRoute?.name === "inbox") await refreshInboxQueue(ctx);
    }
    if (msg.type === "RULES_UPDATED" && currentRoute?.name === "rules") await loadRulesTable();
    if (msg.type === "TEMPLATES_UPDATED" && currentRoute?.name === "templates") await loadTemplatesTable();
  });
}

applyTheme(localStorage.getItem(THEME_KEY) || "dark", false);
applyFontSize(localStorage.getItem(FONT_KEY) || "normal", false);
applyTableDensity(localStorage.getItem(DENSITY_KEY) || "normal", false);
initSidebarAndGlobals();
refreshStatus().then(() => renderCurrentRoute());
setInterval(refreshStatus, 2500);
