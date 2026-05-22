/** Web Push subscription helper. Backend exposes:
 *    GET  /api/push/vapid-public-key → { public_key: base64url, subject }
 *    POST /api/push/subscribe        → { endpoint, keys }
 *    POST /api/push/unsubscribe      → { endpoint }
 *    POST /api/push/test             → self-ping via pywebpush
 */
import { api } from "./api";

function urlB64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const b64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = window.atob(b64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

export async function getPushStatus() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    return { supported: false, permission: "unsupported", subscribed: false };
  }
  const reg = await navigator.serviceWorker.ready;
  const existing = await reg.pushManager.getSubscription();
  return {
    supported: true,
    permission: Notification.permission,
    subscribed: !!existing,
    endpoint_tail: existing ? existing.endpoint.slice(-24) : null,
  };
}

export async function subscribeToPush() {
  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    throw new Error("Push not supported on this browser");
  }
  const perm = await Notification.requestPermission();
  if (perm !== "granted") throw new Error("Permission denied");

  const { data } = await api.get("/push/vapid-public-key");
  if (!data.public_key) throw new Error("Server not configured for push");

  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlB64ToUint8Array(data.public_key),
  });
  const json = sub.toJSON();
  await api.post("/push/subscribe", { endpoint: json.endpoint, keys: json.keys });
  return json;
}

export async function unsubscribeFromPush() {
  if (!("serviceWorker" in navigator)) return { ok: false };
  const reg = await navigator.serviceWorker.ready;
  const sub = await reg.pushManager.getSubscription();
  if (!sub) return { ok: true, already: true };
  const endpoint = sub.endpoint;
  try { await sub.unsubscribe(); } catch { /* browser may still un-register below */ }
  await api.post("/push/unsubscribe", { endpoint });
  return { ok: true };
}

export async function sendTestPush() {
  const { data } = await api.post("/push/test", {});
  return data;
}
