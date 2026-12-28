/* Router URL multi-finestra (History API) con filtri indipendenti per scheda (sessionStorage) */

export function parseRoute(pathname = window.location.pathname) {
  const clean = (pathname || "/").replace(/\/+$/, "") || "/";
  if (clean === "/" || clean === "/documenti") {
    return { name: "documents", params: {}, navPath: "/documenti", title: "Archivio Documenti" };
  }
  const docMatch = clean.match(/^\/documenti\/(\d+)$/);
  if (docMatch) {
    return {
      name: "document_detail",
      params: { docId: Number(docMatch[1]) },
      navPath: "/documenti",
      title: `Documento #${docMatch[1]}`,
    };
  }
  if (clean === "/ingresso") {
    return { name: "inbox", params: {}, navPath: "/ingresso", title: "Ingresso & Coda" };
  }
  if (clean === "/cestino") {
    return { name: "trash", params: {}, navPath: "/cestino", title: "Cestino" };
  }
  if (clean === "/riconciliazione") {
    return { name: "reconcile", params: {}, navPath: "/riconciliazione", title: "Riconciliazione" };
  }
  if (clean === "/fornitori") {
    return { name: "templates", params: {}, navPath: "/fornitori", title: "Fornitori & Template" };
  }
  if (clean === "/regole") {
    return { name: "rules", params: {}, navPath: "/regole", title: "Regole Automazione" };
  }
  if (clean === "/impostazioni") {
    return { name: "settings", params: {}, navPath: "/impostazioni", title: "Impostazioni & Sync" };
  }
  return { name: "documents", params: {}, navPath: "/documenti", title: "Archivio Documenti" };
}

export function getTabState(key, fallback) {
  try {
    const raw = sessionStorage.getItem(`archivio_tab_${key}`);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

export function setTabState(key, value) {
  try {
    sessionStorage.setItem(`archivio_tab_${key}`, JSON.stringify(value));
  } catch {
    // Ignora errori storage
  }
}
