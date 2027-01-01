/* Modulo unico riutilizzabile per bozze locali anti-crash (MIG-25).
 * Salva solo dati non sensibili in localStorage con debounce (~2s).
 * Campi sensibili (password, api_key, passphrase, token, segreti) sono SEMPRE esclusi.
 */

const DRAFT_PREFIX = "archivio_draft:";
const SENSITIVE_KEY_RE = /(pass|pwd|secret|token|api_?key|credential|chiave|recovery|codice_recupero)/i;

function draftKey(scope, id) {
  return `${DRAFT_PREFIX}${String(scope || "generic")}:${String(id ?? "new")}`;
}

function stripSensitiveFields(value) {
  if (typeof value === "string") {
    const trimmed = value.trim();
    if (trimmed.startsWith("{") || trimmed.startsWith("[")) {
      try {
        const parsed = JSON.parse(trimmed);
        if (parsed && typeof parsed === "object") {
          return JSON.stringify(stripSensitiveFields(parsed));
        }
      } catch {
        // Non è JSON valido: lascia invariata la stringa
      }
    }
    return value;
  }
  if (Array.isArray(value)) {
    return value.map((item) => stripSensitiveFields(item));
  }
  if (value && typeof value === "object") {
    const clean = {};
    for (const [k, v] of Object.entries(value)) {
      if (SENSITIVE_KEY_RE.test(k)) continue;
      clean[k] = stripSensitiveFields(v);
    }
    return clean;
  }
  return value;
}

export function saveDraft(scope, id, payload, baseUpdatedAt = "") {
  try {
    const entry = {
      savedAt: new Date().toISOString(),
      baseUpdatedAt: String(baseUpdatedAt || ""),
      payload: stripSensitiveFields(payload),
    };
    localStorage.setItem(draftKey(scope, id), JSON.stringify(entry));
    return true;
  } catch {
    return false;
  }
}

export function loadDraft(scope, id) {
  try {
    const raw = localStorage.getItem(draftKey(scope, id));
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || !("payload" in parsed)) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function clearDraft(scope, id) {
  try {
    localStorage.removeItem(draftKey(scope, id));
  } catch {
    // Non bloccante
  }
}

export function isDraftStale(draft, currentUpdatedAt = "") {
  const base = String(draft?.baseUpdatedAt || "").trim();
  const cur = String(currentUpdatedAt || "").trim();
  return Boolean(base && cur && base !== cur);
}

export function formatDraftTime(isoString) {
  try {
    const d = new Date(isoString);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleTimeString("it-IT", { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

export function createDraftDebouncer(fn, delayMs = 2000) {
  let timer = null;
  return {
    schedule(...args) {
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => {
        timer = null;
        fn(...args);
      }, delayMs);
    },
    cancel() {
      if (timer) {
        clearTimeout(timer);
        timer = null;
      }
    },
  };
}
