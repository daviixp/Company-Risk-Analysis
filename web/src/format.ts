// Display formatting only. Every value arrives already computed by the Python engine.

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function usd(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const sign = v < 0 ? "−" : "";
  const a = Math.abs(v);
  for (const [scale, suffix] of [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]] as const) {
    if (a >= scale) return `${sign}$${(a / scale).toFixed(digits)}${suffix}`;
  }
  return `${sign}$${a.toFixed(0)}`;
}

export function usdFull(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return `${v < 0 ? "−" : ""}$${Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

export function pct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined) return "—";
  return `${(v * 100).toFixed(digits).replace("-", "−")}%`;
}

export function multiple(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined) return "—";
  return `${v.toFixed(digits).replace("-", "−")}×`;
}

export function metricValue(v: number | null | undefined, unit: "x" | "%"): string {
  return unit === "%" ? pct(v) : multiple(v);
}

/** Change between two values: percentage points for % metrics, multiple points for x metrics. */
export function delta(d: number, unit: "x" | "%"): string {
  const s = d > 0 ? "+" : d < 0 ? "−" : "±";
  return unit === "%" ? `${s}${Math.abs(d * 100).toFixed(1)} pp` : `${s}${Math.abs(d).toFixed(2)}×`;
}

export function date(iso: string | null | undefined): string {
  if (!iso) return "—";
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

export function fye(iso: string | null | undefined): string {
  return iso ? `FYE ${date(iso)}` : "—";
}

export function shortFye(iso: string): string {
  const [y, m] = iso.split("-").map(Number);
  return `${MONTHS[m - 1]} ${String(y).slice(2)}`;
}

export function dateTime(iso: string): string {
  if (!iso.includes("T")) return date(iso);
  const t = new Date(iso);
  if (Number.isNaN(t.getTime())) return iso;
  return `${date(iso)}, ${String(t.getUTCHours()).padStart(2, "0")}:${String(t.getUTCMinutes()).padStart(2, "0")} UTC`;
}

export function statusLabel(s: string): string {
  return { not_meaningful: "Not meaningful", unavailable: "Unavailable", not_evaluable: "Not evaluable",
    triggered: "Review", not_triggered: "Did not fire", missing: "Missing", conflict: "Conflict", ok: "Reported" }[s] ?? s;
}
