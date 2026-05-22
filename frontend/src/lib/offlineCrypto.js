/* AES-GCM encryption for offline-cached IndexedDB data.
   Key is derived from a user-session passphrase. */

const enc = new TextEncoder();
const dec = new TextDecoder();

async function deriveKey(passphrase, saltStr = "neuroalert-v1") {
  const keyMaterial = await window.crypto.subtle.importKey(
    "raw",
    enc.encode(passphrase),
    "PBKDF2",
    false,
    ["deriveBits", "deriveKey"]
  );
  return window.crypto.subtle.deriveKey(
    { name: "PBKDF2", salt: enc.encode(saltStr), iterations: 100000, hash: "SHA-256" },
    keyMaterial,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"]
  );
}

function bytesToB64(bytes) {
  let s = ""; const u8 = new Uint8Array(bytes);
  for (let i = 0; i < u8.byteLength; i++) s += String.fromCharCode(u8[i]);
  return btoa(s);
}
function b64ToBytes(b64) {
  const s = atob(b64); const u8 = new Uint8Array(s.length);
  for (let i = 0; i < s.length; i++) u8[i] = s.charCodeAt(i);
  return u8;
}

export async function encrypt(passphrase, plaintext) {
  const key = await deriveKey(passphrase);
  const iv = window.crypto.getRandomValues(new Uint8Array(12));
  const ct = await window.crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, enc.encode(plaintext));
  return { ciphertext: bytesToB64(ct), iv: bytesToB64(iv) };
}

export async function decrypt(passphrase, ciphertextB64, ivB64) {
  const key = await deriveKey(passphrase);
  const iv = b64ToBytes(ivB64);
  const ct = b64ToBytes(ciphertextB64);
  const pt = await window.crypto.subtle.decrypt({ name: "AES-GCM", iv }, key, ct);
  return dec.decode(pt);
}

/* IndexedDB wrapper for a single "offline_queue" store */
const DB_NAME = "neuroalert_offline";
const STORE = "queue";

function openDB() {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE, { keyPath: "local_id" });
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function queueAction(action) {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    tx.objectStore(STORE).put(action);
    tx.oncomplete = () => {
      // Request background sync so the browser retries when network comes back.
      if ("serviceWorker" in navigator && "SyncManager" in window) {
        navigator.serviceWorker.ready
          .then((reg) => reg.sync.register("neuroalert-offline-queue"))
          .catch(() => { /* best-effort — browsers without SyncManager use online listener */ });
      }
      resolve(true);
    };
    tx.onerror = () => reject(tx.error);
  });
}

export async function listQueue() {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, "readonly");
    const req = tx.objectStore(STORE).getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
}

export async function clearQueue(ids) {
  const db = await openDB();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, "readwrite");
    const s = tx.objectStore(STORE);
    ids.forEach((id) => s.delete(id));
    tx.oncomplete = () => resolve(true);
    tx.onerror = () => reject(tx.error);
  });
}

/* Session passphrase — derived from user_id + email (in-memory or sessionStorage). */
export function getSessionPassphrase(user) {
  if (!user) return null;
  const key = `neuroalert_passphrase_${user.id}`;
  let p = sessionStorage.getItem(key);
  if (!p) {
    p = `${user.id}|${user.email}|${Date.now()}`;
    sessionStorage.setItem(key, p);
  }
  return p;
}
