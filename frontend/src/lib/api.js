import axios from "axios";

export const API = `${process.env.REACT_APP_BACKEND_URL}/api`;

export const api = axios.create({
  baseURL: API,
  withCredentials: true,
});

// Paths that are EXPECTED to 401 when the user isn't logged in — callers handle it.
const SILENT_401_PATHS = [
  "/auth/me",
  "/auth/login",
  "/auth/refresh",
  "/auth/logout",
];

function isSilent401(url) {
  if (!url) return false;
  return SILENT_401_PATHS.some((p) => url.includes(p));
}

let redirectScheduled = false;
function scheduleLoginRedirect() {
  if (redirectScheduled) return;
  if (typeof window === "undefined") return;
  if (window.location.pathname.startsWith("/login")) return;
  redirectScheduled = true;
  // Give any in-flight UI a tick to settle, then bounce to login.
  setTimeout(() => {
    try {
      const from = window.location.pathname + window.location.search;
      window.location.replace(`/login?from=${encodeURIComponent(from)}`);
    } catch {
      window.location.replace("/login");
    }
  }, 50);
}

api.interceptors.response.use(
  (r) => r,
  (err) => {
    const status = err?.response?.status;
    const url = err?.config?.url || "";
    // On a 401 against any authenticated endpoint, the session is gone or the
    // cookie wasn't sent. Redirect to login ONCE and swallow the error so it
    // doesn't surface as "Uncaught runtime error".
    if (status === 401 && !isSilent401(url)) {
      scheduleLoginRedirect();
      // Return a resolved-but-empty response so callers' .then() chains don't
      // crash. The page will unmount during the redirect.
      return Promise.resolve({ data: null, status: 401, __authRedirect: true });
    }
    return Promise.reject(err);
  },
);

export function formatApiError(detail) {
  if (detail == null) return "Something went wrong.";
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((e) => (e?.msg ? e.msg : JSON.stringify(e))).join(" ");
  if (detail?.msg) return detail.msg;
  return String(detail);
}
