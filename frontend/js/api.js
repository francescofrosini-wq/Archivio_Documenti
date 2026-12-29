/* Client HTTP centralizzato verso il backend FastAPI locale */

function getLocalSessionToken() {
  return document.querySelector('meta[name="archivio-local-token"]')?.getAttribute("content") || "";
}

export async function apiJson(url, options = {}) {
  const method = String(options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const tok = getLocalSessionToken();
    if (tok && !headers["X-Local-Token"]) {
      headers["X-Local-Token"] = tok;
    }
  }
  const resp = await fetch(url, { ...options, headers });
  const text = await resp.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text || "Risposta non valida dal programma locale." };
  }
  if (!resp.ok) {
    const msg = data.detail || data.error || data.message || "Operazione non riuscita. Riprova tra poco.";
    throw new Error(typeof msg === "string" ? msg : "Dati non validi inviati al programma locale.");
  }
  return data;
}

export function apiPostJson(url, payload = {}) {
  return apiJson(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function apiPutJson(url, payload = {}) {
  return apiJson(url, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function apiDelete(url) {
  return apiJson(url, { method: "DELETE" });
}

export function apiPrecheckBatch(fileList, { discardBlank = true } = {}) {
  const fd = new FormData();
  for (const file of fileList) {
    fd.append("files", file);
  }
  const qs = new URLSearchParams({ discard_blank: String(!!discardBlank) });
  return apiJson(`/api/precheck-batch?${qs.toString()}`, { method: "POST", body: fd });
}

export function apiUploadBatch(
  fileList,
  { splitScanned = true, forcePro = false, intakeMode = "AUTO", discardBlank = true, skipPagesMap = null } = {}
) {
  const fd = new FormData();
  for (const file of fileList) {
    fd.append("files", file);
  }
  const qs = new URLSearchParams({
    split_scanned: String(!!splitScanned),
    force_pro: String(!!forcePro),
    intake_mode: String(intakeMode || "AUTO"),
    discard_blank: String(!!discardBlank),
  });
  if (skipPagesMap && Object.keys(skipPagesMap).length > 0) {
    qs.set("skip_pages_json", JSON.stringify(skipPagesMap));
  }
  return apiJson(`/api/upload-batch?${qs.toString()}`, { method: "POST", body: fd });
}
