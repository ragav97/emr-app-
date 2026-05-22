import { useEffect, useState } from "react";

/**
 * Derives:
 *   • online           – browser online flag
 *   • connectionQuality – "good" | "poor" | "offline"
 *
 * Uses the Network Information API when available and polls every 15s.
 */
export function useConnectionStatus() {
  const [online, setOnline] = useState(
    typeof navigator === "undefined" ? true : navigator.onLine,
  );
  const [connectionQuality, setConnectionQuality] = useState("good");

  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener("online", on);
    window.addEventListener("offline", off);

    const probe = () => {
      if (!navigator.onLine) {
        setConnectionQuality("offline");
        return;
      }
      const c =
        navigator.connection ||
        navigator.mozConnection ||
        navigator.webkitConnection;
      if (!c) {
        setConnectionQuality("good");
        return;
      }
      if (c.effectiveType === "4g" && (c.downlink || 10) > 1.5) {
        setConnectionQuality("good");
      } else if (c.effectiveType === "3g" || (c.downlink || 0) < 1.5) {
        setConnectionQuality("poor");
      } else {
        setConnectionQuality("good");
      }
    };
    probe();

    const c = navigator.connection;
    if (c && c.addEventListener) c.addEventListener("change", probe);
    const poll = setInterval(probe, 15000);

    return () => {
      window.removeEventListener("online", on);
      window.removeEventListener("offline", off);
      if (c && c.removeEventListener) c.removeEventListener("change", probe);
      clearInterval(poll);
    };
  }, []);

  return { online, connectionQuality };
}
