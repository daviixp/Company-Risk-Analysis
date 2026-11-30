import type { Analysis, Commentary, Company, Meta, Peers, Settings } from "./types";

export class ApiError extends Error {
  constructor(public kind: string, message: string, public status: number) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit & { signal?: AbortSignal }): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, init);
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError("network", "Could not reach the local API. Is `python -m api` running?", 0);
  }
  if (!res.ok) {
    let kind = "http", message = `Request failed (HTTP ${res.status}).`;
    try {
      const body = await res.json();
      const d = body?.detail;
      if (d && typeof d === "object") ({ kind = kind, message = message } = d);
      else if (typeof d === "string") message = d;
    } catch { /* non-JSON error body */ }
    throw new ApiError(kind, message, res.status);
  }
  return res.json() as Promise<T>;
}

export function query(settings: Settings, defaults: Record<string, number>): string {
  const p = new URLSearchParams({ years: String(settings.years) });
  for (const [k, v] of Object.entries(settings.thresholds)) if (defaults[k] !== v) p.set(k, String(v));
  return p.toString();
}

export const api = {
  meta: () => request<Meta>("/api/meta"),
  companies: () => request<Company[]>("/api/companies"),
  analysis: (ticker: string, qs: string, signal?: AbortSignal) =>
    request<Analysis>(`/api/analysis/${encodeURIComponent(ticker)}?${qs}`, { signal }),
  peers: (qs: string, signal?: AbortSignal) => request<Peers>(`/api/peers?${qs}`, { signal }),
  aiCached: (ticker: string, s: Settings) => post<{ commentary: Commentary | null }>(`/api/ai/${ticker}/cached`, s),
  aiGenerate: (ticker: string, s: Settings) => post<{ commentary: Commentary }>(`/api/ai/${ticker}`, s),
};

function post<T>(path: string, body: unknown): Promise<T> {
  return request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

/** Downloads a file produced by the API (zip bundle or CSV) without leaving the page. */
export async function download(path: string, filename: string, body?: unknown): Promise<void> {
  const res = await fetch(path, body === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  if (!res.ok) throw new ApiError("download", `Export failed (HTTP ${res.status}).`, res.status);
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
