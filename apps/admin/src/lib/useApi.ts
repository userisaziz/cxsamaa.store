import { useCallback, useEffect, useRef, useState } from "react";
import { api, errorText } from "../api/client";

/**
 * Load one endpoint. Returns the data, an error message and a retry.
 * With `pollMs`, reloads on that interval; later reloads are quiet (no loading flag, no flicker).
 */
export function useApi<T>(path: string | null, pollMs?: number) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(path !== null);
  const [tick, setTick] = useState(0);
  const hasData = useRef(false);

  useEffect(() => {
    if (path === null) return;
    let alive = true;
    if (!hasData.current) setLoading(true);
    setError(null);
    api<T>("GET", path)
      .then((d) => {
        if (!alive) return;
        hasData.current = true;
        setData(d);
      })
      .catch((e) => alive && setError(errorText(e)))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [path, tick]);

  useEffect(() => {
    if (!pollMs || path === null) return;
    const id = window.setInterval(() => setTick((t) => t + 1), pollMs);
    return () => window.clearInterval(id);
  }, [pollMs, path]);

  const retry = useCallback(() => {
    hasData.current = false;
    setTick((t) => t + 1);
  }, []);
  return { data, error, loading, retry, setData };
}
