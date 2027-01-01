/* Controller principale dell'app multi-finestra: routing URL, sidebar 📌, orologio, guardie unsaved e BroadcastChannel */

import { apiJson, apiPostJson } from "./api.js";
import { formatLocalDateTimeCompact, setLocalizationPrefs } from "./formatters.js";
import { parseRoute } from "./router.js";
import {
  DENSITY_KEY,
  FONT_FAMILY_KEY,
  FONT_KEY,
  PANEL_CONTRAST_KEY,
  SHOW_TECH_KEY,
  SIDEBAR_CLOCK_KEY,
  SIDEBAR_PIN_KEY,
  THEME_KEY,
  applyFontFamily,
  applyFontSize,
  applyPanelContrast,
  applyShortcutProfile,
  applyShowTechnical,
  applySidebarClockVisibility,
  applyTableDensity,
  applyTheme,
  initGlobalModals,
  openModal,
  showConfirm,
  toast,
  updateActivityBanner,
} from "./ui_helpers.js";
import { cleanupDocumentDetailView, renderDocumentDetailView } from "./views/document_detail_view.js";
import { loadDocumentsTable, renderDocumentsView, updateDocumentsKpi } from "./views/documents_view.js";
import { handleBatchUpload, refreshInboxQueue, renderInboxView } from "./views/inbox_view.js";
import { loadReconcile, renderReconcileView } from "./views/reconcile_view.js";
import { loadRulesTable, loadTemplatesTable, renderRulesView, renderTemplatesView } from "./views/rules_templates_view.js";
import { renderSettingsView } from "./views/settings_view.js";
import { describeEncryptedSyncState, hasPendingRecoveryKey } from "./views/sync_encrypted_panel.js";
import { renderTrashView } from "./views/trash_view.js";
import { onSyncEvent, openInNewWindow } from "./window_sync.js";

let currentRoute = null;
let lastRenderedPath = window.location.pathname;
let lastQueueSignature = "";
let lastServerUiPrefsSig = "";
let wasActivityVisible = false;
let beforeLeaveGuard = null;
let statusPollTimer = null;
let statusPollInFlight = false;

const IDLE_POLL_MS = 15000;
const ACTIVE_POLL_MS = 2500;

const ctx = {
  lastStatus: null,
  navigate,
  refreshStatus,
  bindNavLinks,
  setBeforeLeaveGuard(fn) { beforeLeaveGuard = typeof fn === "function" ? fn : null; },
  clearBeforeLeaveGuard() { beforeLeaveGuard = null; },
};

function highlightSidebar(navPath) {
  document.querySelectorAll(".sidebar-nav .nav-item[data-route]").forEach((el) => {
    el.classList.toggle("active", el.dataset.route === navPath);
  });
}

function updateSidebarClock() {
  const el = document.getElementById("sidebarClock");
  if (!el) return;
  el.textContent = formatLocalDateTimeCompact(new Date());
}

function applySidebarPin(pinned) {
  const shell = document.getElementById("appShell");
  const btn = document.getElementById("btnPinSidebar");
  const isPinned = pinned !== false;
  shell?.classList.toggle("sidebar-unpinned", !isPinned);
  btn?.classList.toggle("pinned", isPinned);
  if (btn) btn.title = isPinned ? "Sgancia menu laterale (auto-scomparsa)" : "Ancora menu laterale";
  localStorage.setItem(SIDEBAR_PIN_KEY, isPinned ? "1" : "0");
}

async function renderCurrentRoute() {
  const root = document.getElementById("viewRoot");
  if (!root) return;
  cleanupDocumentDetailView();
  ctx.clearBeforeLeaveGuard();
  currentRoute = parseRoute(window.location.pathname);
  lastRenderedPath = window.location.pathname;
  highlightSidebar(currentRoute.navPath);
  document.title = `${currentRoute.title} — Archivio Documenti Pro`;

  if (currentRoute.name === "inbox") {
    await renderInboxView(root, ctx);
  } else if (currentRoute.name === "document_detail") {
    await renderDocumentDetailView(root, currentRoute.params.docId, ctx);
  } else if (currentRoute.name === "trash") {
    await renderTrashView(root, ctx);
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

export async function navigate(path, { force = false } = {}) {
  const target = path.startsWith("/") ? path : `/${path}`;
  if (!force && beforeLeaveGuard) {
    const canLeave = await beforeLeaveGuard();
    if (!canLeave) return false;
  }
  if (window.location.pathname !== target) {
    window.history.pushState({}, "", target);
  }
  await renderCurrentRoute();
  return true;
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

    if (d.localization) {
      setLocalizationPrefs({
        dateFormat: d.localization.date_format,
        numberFormat: d.localization.number_format,
        textCaseMode: d.localization.text_case_mode,
      });
      updateSidebarClock();
    }
    if (d.ui_preferences) {
      const uiSig = JSON.stringify([
        d.ui_preferences.font_family,
        Boolean(d.ui_preferences.show_technical),
        d.ui_preferences.show_sidebar_clock !== false,
        d.ui_preferences.shortcut_profile,
      ]);
      if (uiSig !== lastServerUiPrefsSig) {
        lastServerUiPrefsSig = uiSig;
        applyFontFamily(d.ui_preferences.font_family, false);
        applyShowTechnical(d.ui_preferences.show_technical, false);
        applySidebarClockVisibility(d.ui_preferences.show_sidebar_clock, false);
        applyShortcutProfile(d.ui_preferences.shortcut_profile, false);
      }
    }

    const verEl = document.getElementById("appVersionBadge");
    if (verEl) verEl.textContent = `v${d.version || "0.1.2"}`;

    const pill = document.getElementById("connStatusPill");
    if (pill) {
      const keySrc = String(d.api_key_source || "NONE").toUpperCase();
      if (keySrc === "NONE" || !keySrc) {
        pill.textContent = "AI: OFF";
        pill.className = "conn-pill warn";
        pill.title = "Chiave Gemini AI non ancora configurata";
      } else {
        pill.textContent = "AI: OK";
        pill.className = "conn-pill ok";
        pill.title = keySrc === "DB"
          ? "Chiave Gemini AI salvata in archivio locale protetto"
          : "Chiave Gemini AI letta dall'ambiente di sistema";
      }
    }

    const dbPill = document.getElementById("dbStatusPill");
    if (dbPill) {
      dbPill.textContent = "DB: OK";
      dbPill.className = "conn-pill ok";
      dbPill.title = `Archivio locale pronto (schema v${d.schema_version ?? "?"})`;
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

    const tBadge = document.getElementById("badgeTrash");
    const tCount = Number(d.trash_count || 0);
    if (tBadge) {
      tBadge.textContent = String(tCount);
      tBadge.classList.toggle("hidden", tCount === 0);
    }

    const syncDot = document.getElementById("syncStatusDot");
    const syncBar = document.getElementById("syncAlertBar");
    const syncText = document.getElementById("syncAlertText");
    const encSt = d.sync_enc_status || {};
    const st = d.sync_status || {};
    if (encSt.configured) {
      const desc = describeEncryptedSyncState(encSt);
      const dotCls = desc.dot === "ok" ? "ok" : (desc.dot === "warn" ? "warn" : (desc.dot === "err" ? "err" : ""));
      if (syncDot) {
        syncDot.textContent = desc.short;
        syncDot.className = dotCls ? `sync-dot ${dotCls}` : "sync-dot";
        syncDot.title = `${desc.label}${encSt.message ? ` — ${encSt.message}` : ""}`;
      }
      if (syncBar && syncText) {
        const encState = String(encSt.state || "").toUpperCase();
        const showAlert = ["AGGIORNAMENTO_DISPONIBILE", "CONFLITTO_REALE", "INCOMPATIBILE", "BLOCCATO"].includes(encState);
        syncBar.classList.toggle("hidden", !showAlert);
        if (showAlert) syncText.textContent = `${desc.label} — ${encSt.message || "Controlla Impostazioni Sync cifrato"}`;
      }
    } else {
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
        syncDot.title = st.message || "Stato Sync 2 PC";
      }
      if (syncBar && syncText) {
        const showAlert = Boolean(st.configured && (st.remote_newer || st.remote_schema_newer || st.conflict_risk));
        syncBar.classList.toggle("hidden", !showAlert);
        if (showAlert) syncText.textContent = `🔄 ${st.message || "Aggiornamento Sync disponibile"}`;
      }
    }

    const qSig = JSON.stringify([
      qCounts.in_coda || 0,
      qCounts.posticipati || 0,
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
      updateActivityBanner(d.activity.phase, d.activity.message, d.activity.progress, true, {
        jobLabel: d.activity.job_label || "",
        jobProgress: d.activity.job_progress ?? null,
        jobStartedAt: d.activity.job_started_at || 0,
      });
      wasActivityVisible = true;
    } else if (wasActivityVisible || !document.getElementById("activityBanner")?.classList.contains("hidden")) {
      updateActivityBanner("PRONTO", "", 0, false);
      wasActivityVisible = false;
    }
    if (currentRoute?.name === "documents") updateDocumentsKpi(d);
    if (currentRoute?.name === "inbox" && (qActive > 0 || d.activity?.active || queueChanged)) {
      await refreshInboxQueue(ctx);
    }
    return qActive > 0 || Boolean(d.activity?.active) || Boolean(d.worker_running);
  } catch {
    const pill = document.getElementById("connStatusPill");
    if (pill) {
      pill.textContent = "AI: --";
      pill.className = "conn-pill err";
      pill.title = "Server locale non raggiungibile";
    }
    const dbPill = document.getElementById("dbStatusPill");
    if (dbPill) {
      dbPill.textContent = "DB: OFF";
      dbPill.className = "conn-pill err";
      dbPill.title = "Connessione all'archivio locale assente";
    }
    return false;
  }
}

function scheduleNextStatusPoll(delayMs = IDLE_POLL_MS) {
  if (statusPollTimer) clearTimeout(statusPollTimer);
  if (document.hidden) {
    statusPollTimer = null;
    return;
  }
  statusPollTimer = setTimeout(async () => {
    if (document.hidden || statusPollInFlight) {
      scheduleNextStatusPoll(IDLE_POLL_MS);
      return;
    }
    statusPollInFlight = true;
    let isBusy = false;
    try {
      isBusy = Boolean(await refreshStatus());
    } finally {
      statusPollInFlight = false;
    }
    scheduleNextStatusPoll(isBusy ? ACTIVE_POLL_MS : IDLE_POLL_MS);
  }, delayMs);
}

function isFileDrag(e) {
  const dt = e?.dataTransfer;
  if (!dt) return false;
  if (dt.types && Array.from(dt.types).some((t) => String(t).toLowerCase() === "files")) return true;
  if (dt.items && Array.from(dt.items).some((it) => it && it.kind === "file")) return true;
  return false;
}

function hideDragOverlay() {
  document.getElementById("dragOverlay")?.classList.remove("active");
}

function initSidebarAndGlobals() {
  initGlobalModals();
  bindNavLinks(document);

  if (window.location.port === "8766") {
    document.getElementById("devPortBadge")?.classList.remove("hidden");
    document.body.classList.add("is-dev-port");
  }

  applySidebarPin(localStorage.getItem(SIDEBAR_PIN_KEY) !== "0");
  document.getElementById("btnPinSidebar")?.addEventListener("click", () => {
    const currentlyPinned = localStorage.getItem(SIDEBAR_PIN_KEY) !== "0";
    applySidebarPin(!currentlyPinned);
  });

  document.querySelectorAll("[data-popout]").forEach((btn) => {
    btn.addEventListener("click", () => openInNewWindow(btn.dataset.popout));
  });

  document.getElementById("btnQuickHelp")?.addEventListener("click", () => openModal("helpModal"));

  document.getElementById("btnThemeToggle")?.addEventListener("click", () => {
    const next = document.body.classList.contains("theme-light") ? "dark" : "light";
    applyTheme(next, true);
  });

  document.getElementById("btnShutdown")?.addEventListener("click", async (e) => {
    if (beforeLeaveGuard && !(await beforeLeaveGuard())) return;
    if (!(await showConfirm("Arresto server", "Arrestare il server locale di Archivio Documenti Pro?"))) return;
    try { await apiPostJson("/api/shutdown"); toast("Arresto server in corso..."); }
    catch (err) { toast(`Errore arresto server: ${err.message || err}`, "err"); }
  });

  window.addEventListener("popstate", async () => {
    if (beforeLeaveGuard) {
      const canLeave = await beforeLeaveGuard();
      if (!canLeave) {
        window.history.pushState({}, "", lastRenderedPath);
        return;
      }
    }
    await renderCurrentRoute();
  });

  window.addEventListener("beforeunload", (e) => {
    const encSt = ctx.lastStatus?.sync_enc_status;
    if (hasPendingRecoveryKey() || (encSt?.configured && String(encSt.state || "").toUpperCase() === "DA_INVIARE")) {
      e.preventDefault();
      e.returnValue = "";
    }
  });

  // Drag & drop PDF globale sicuro: previene apertura nel browser e resetta l'overlay se si cambia scheda/finestra
  window.addEventListener("dragenter", (e) => {
    if (!isFileDrag(e)) return;
    e.preventDefault();
    document.getElementById("dragOverlay")?.classList.add("active");
  });
  window.addEventListener("dragover", (e) => {
    if (!isFileDrag(e)) return;
    e.preventDefault();
    if (e.dataTransfer) e.dataTransfer.dropEffect = "copy";
    document.getElementById("dragOverlay")?.classList.add("active");
  });
  window.addEventListener("dragleave", (e) => {
    if (e.relatedTarget === null || e.clientX <= 0 || e.clientY <= 0) hideDragOverlay();
  });
  window.addEventListener("dragend", hideDragOverlay);
  window.addEventListener("blur", hideDragOverlay);
  window.addEventListener("focus", hideDragOverlay);
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") hideDragOverlay();
  });
  document.addEventListener("visibilitychange", async () => {
    hideDragOverlay();
    if (document.hidden) {
      if (statusPollTimer) {
        clearTimeout(statusPollTimer);
        statusPollTimer = null;
      }
      return;
    }
    const isBusy = Boolean(await refreshStatus());
    scheduleNextStatusPoll(isBusy ? ACTIVE_POLL_MS : IDLE_POLL_MS);
  });
  window.addEventListener("drop", async (e) => {
    hideDragOverlay();
    if (!isFileDrag(e)) return;
    e.preventDefault();
    const dropped = Array.from(e.dataTransfer?.files || []);
    const files = dropped.filter((f) => {
      const name = String(f?.name || "").toLowerCase();
      return name.endsWith(".pdf") || name.endsWith(".xml") || name.endsWith(".p7m") || name.endsWith(".zip");
    });
    if (!files.length) {
      if (dropped.length) {
        toast("Formato non supportato: carica file PDF, XML, P7M o ZIP.");
      }
      return;
    }
    if (currentRoute?.name !== "inbox") {
      const moved = await navigate("/ingresso");
      if (!moved) return;
    }
    await handleBatchUpload(files, ctx);
    scheduleNextStatusPoll(ACTIVE_POLL_MS);
  });

  onSyncEvent(async (msg) => {
    if (msg.type === "THEME_CHANGED") applyTheme(msg.payload?.mode || "dark", false);
    if (msg.type === "CONTRAST_CHANGED") applyPanelContrast(msg.payload?.preset || "standard", false);
    if (msg.type === "FONT_CHANGED") applyFontSize(msg.payload?.preset || "normal", false);
    if (msg.type === "FONT_FAMILY_CHANGED") applyFontFamily(msg.payload?.family || "modern", false);
    if (msg.type === "DENSITY_CHANGED") applyTableDensity(msg.payload?.density || "normal", false);
    if (msg.type === "TECH_CHANGED") applyShowTechnical(msg.payload?.show, false);
    if (msg.type === "CLOCK_CHANGED") applySidebarClockVisibility(msg.payload?.show, false);
    if (msg.type === "SHORTCUT_PROFILE_CHANGED") applyShortcutProfile(msg.payload?.profile, false);
    if (msg.type === "LOCALIZATION_CHANGED") {
      setLocalizationPrefs(msg.payload || {});
      updateSidebarClock();
      if (currentRoute?.name === "documents") await loadDocumentsTable(ctx);
      if (currentRoute?.name === "document_detail") {
        if (beforeLeaveGuard) {
          toast("Preferenze formato aggiornate in un'altra finestra (salva per applicarle qui).");
        } else {
          await renderCurrentRoute();
        }
      }
    }
    if (msg.type === "DOC_UPDATED" || msg.type === "DOC_DELETED" || msg.type === "SYNC_COMPLETED") {
      await refreshStatus();
      if (currentRoute?.name === "documents") await loadDocumentsTable(ctx);
      if (currentRoute?.name === "reconcile") await loadReconcile(ctx);
      if (msg.type === "SYNC_COMPLETED") {
        if (currentRoute?.name === "inbox") await refreshInboxQueue(ctx);
        if (currentRoute?.name === "rules") await loadRulesTable();
        if (currentRoute?.name === "templates") await loadTemplatesTable();
        if (currentRoute?.name === "trash" || currentRoute?.name === "document_detail") {
          if (beforeLeaveGuard) {
            toast("Archivio aggiornato (salva o chiudi prima di ricaricare questa scheda).");
          } else {
            await renderCurrentRoute();
          }
        }
      }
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
applyPanelContrast(localStorage.getItem(PANEL_CONTRAST_KEY) || "standard", false);
applyFontSize(localStorage.getItem(FONT_KEY) || "normal", false);
applyFontFamily(localStorage.getItem(FONT_FAMILY_KEY) || "modern", false);
applyTableDensity(localStorage.getItem(DENSITY_KEY) || "normal", false);
applyShowTechnical(localStorage.getItem(SHOW_TECH_KEY) === "1", false);
applySidebarClockVisibility(localStorage.getItem(SIDEBAR_CLOCK_KEY) !== "0", false);
initSidebarAndGlobals();
updateSidebarClock();
setInterval(updateSidebarClock, 30000);
refreshStatus().then(async (isBusy) => {
  await renderCurrentRoute();
  scheduleNextStatusPoll(isBusy ? ACTIVE_POLL_MS : IDLE_POLL_MS);
});
