/* Sincronizzazione in tempo reale tra più finestre/schede sullo stesso PC (BroadcastChannel) */

const CHANNEL_NAME = "archivio_documenti_pro_sync_v1";
const TAB_ID = `${Date.now()}_${Math.random().toString(16).slice(2, 8)}`;

const listeners = new Set();
let channel = null;

try {
  if (typeof BroadcastChannel !== "undefined") {
    channel = new BroadcastChannel(CHANNEL_NAME);
    channel.onmessage = (event) => {
      const msg = event.data;
      if (!msg || msg.sender === TAB_ID) return;
      listeners.forEach((fn) => {
        try {
          fn(msg);
        } catch (err) {
          console.error("Errore listener window_sync:", err);
        }
      });
    };
  }
} catch {
  channel = null;
}

export function broadcastEvent(type, payload = {}) {
  if (!channel) return;
  try {
    channel.postMessage({ type, payload, sender: TAB_ID, ts: Date.now() });
  } catch {
    // Canale non disponibile
  }
}

export function onSyncEvent(handler) {
  listeners.add(handler);
  return () => listeners.delete(handler);
}

export function openInNewWindow(path) {
  const target = path.startsWith("/") ? path : `/${path}`;
  window.open(target, "_blank", "noopener");
}
