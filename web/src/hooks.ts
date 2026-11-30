import { useCallback, useEffect, useState } from "react";
import { ApiError } from "./api";

// ---------------------------------------------------------------- routing: #/company/AAPL/overview, #/compare

export type View = "overview" | "trends" | "flags" | "evidence" | "memo";
export const VIEWS: { id: View; label: string }[] = [
  { id: "overview", label: "Overview" },
  { id: "trends", label: "Trends" },
  { id: "flags", label: "Flags" },
  { id: "evidence", label: "Evidence" },
  { id: "memo", label: "Memo" },
];

export type Route =
  | { page: "company"; ticker: string; view: View }
  | { page: "compare" }
  | { page: "methodology" };

export function parseHash(hash: string, fallbackTicker: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean);
  if (parts[0] === "compare") return { page: "compare" };
  if (parts[0] === "methodology") return { page: "methodology" };
  if (parts[0] === "company" && parts[1]) {
    const view = VIEWS.some((v) => v.id === parts[2]) ? (parts[2] as View) : "overview";
    return { page: "company", ticker: parts[1].toUpperCase(), view };
  }
  return { page: "company", ticker: fallbackTicker, view: "overview" };
}

export function href(route: Route): string {
  if (route.page === "company") return `#/company/${route.ticker}/${route.view}`;
  return `#/${route.page}`;
}

export function useHash(): string {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const on = () => setHash(window.location.hash);
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return hash;
}

// ---------------------------------------------------------------- data fetching with a small result cache

const cache = new Map<string, unknown>();

export interface Loadable<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  reload: () => void;
}

/** Fetches once per key; switching views never refetches. A new key never shows the previous key's data. */
export function useResource<T>(key: string | null, load: (signal: AbortSignal) => Promise<T>): Loadable<T> {
  const [state, setState] = useState<{ key: string | null; data: T | null; error: ApiError | null }>(
    () => ({ key, data: key ? ((cache.get(key) as T) ?? null) : null, error: null }));
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!key) return;
    if (cache.has(key) && nonce === 0) {
      setState({ key, data: cache.get(key) as T, error: null });
      return;
    }
    const ctrl = new AbortController();
    setState({ key, data: null, error: null });
    load(ctrl.signal).then(
      (data) => { cache.set(key, data); setState({ key, data, error: null }); },
      (err) => { if (err.name !== "AbortError") setState({ key, data: null, error: err }); },
    );
    return () => ctrl.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, nonce]);

  const reload = useCallback(() => { if (key) cache.delete(key); setNonce((n) => n + 1); }, [key]);
  const fresh = state.key === key;
  return { data: fresh ? state.data : null, error: fresh ? state.error : null, loading: !!key && (!fresh || (!state.data && !state.error)), reload };
}

// ---------------------------------------------------------------- persisted settings

export function useStored<T>(name: string, initial: T): [T, (v: T) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const raw = localStorage.getItem(name);
      return raw ? { ...initial, ...JSON.parse(raw) } : initial;
    } catch {
      return initial;
    }
  });
  const set = useCallback((v: T) => {
    setValue(v);
    try { localStorage.setItem(name, JSON.stringify(v)); } catch { /* private mode */ }
  }, [name]);
  return [value, set];
}

export function useMediaQuery(q: string): boolean {
  const [m, setM] = useState(() => window.matchMedia(q).matches);
  useEffect(() => {
    const mq = window.matchMedia(q);
    const on = () => setM(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, [q]);
  return m;
}
