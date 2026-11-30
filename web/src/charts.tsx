import { useEffect, useId, useRef, useState } from "react";
import { fye, multiple, pct, shortFye, usd } from "./format";

// Hand-drawn SVG charts: honest zero baselines, hairline grids, explicit units, gaps for missing values.
// Every chart also renders a visually hidden data table for screen readers.

export type Unit = "usd" | "%" | "x";
export interface Series { label: string; values: (number | null)[]; dash?: string }

const COLORS = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)"];

export function niceTicks(min: number, max: number, count = 4): number[] {
  if (min === max) { min = Math.min(0, min); max = max === 0 ? 1 : Math.max(0, max); }
  const span = max - min;
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const start = Math.floor(min / step) * step;
  const ticks: number[] = [];
  for (let v = start; v <= max + step * 0.5; v += step) ticks.push(Math.round(v / step) * step);
  if (ticks[ticks.length - 1] < max) ticks.push(ticks[ticks.length - 1] + step);
  return ticks;
}

export function fmtUnit(v: number | null, unit: Unit, digits?: number): string {
  if (v === null) return "—";
  if (unit === "usd") return usd(v, digits ?? 2);
  if (unit === "%") return pct(v, digits ?? 1);
  return multiple(v, digits ?? 2);
}

function axisLabel(v: number, unit: Unit): string {
  if (unit === "usd") return v === 0 ? "0" : usd(v, Math.abs(v) >= 1e9 && Math.abs(v) < 1e10 ? 1 : 0);
  if (unit === "%") return `${Math.round(v * 100)}%`;
  return `${+v.toFixed(2)}×`;
}

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [w, setW] = useState(640);
  useEffect(() => {
    if (!ref.current) return;
    const ro = new ResizeObserver(([e]) => setW(Math.max(260, e.contentRect.width)));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);
  return [ref, w];
}

interface ChartProps {
  title: string;
  periods: string[];
  series: Series[];
  unit: Unit;
  kind: "bar" | "line";
  height?: number;
  reference?: { value: number; label: string };
  caption?: string;
}

export function Chart({ title, periods, series, unit, kind, height = 260, reference, caption }: ChartProps) {
  const [wrap, width] = useWidth<HTMLDivElement>();
  const [hover, setHover] = useState<number | null>(null);
  const tableId = useId();
  const pad = { l: 52, r: 12, t: 16, b: 30 };
  const iw = width - pad.l - pad.r, ih = height - pad.t - pad.b;
  const all = series.flatMap((s) => s.values).filter((v): v is number => v !== null);
  if (reference) all.push(reference.value);
  const ticks = niceTicks(Math.min(0, ...all), Math.max(0, ...all, 0));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const y = (v: number) => pad.t + ih - ((v - lo) / (hi - lo || 1)) * ih;
  const band = iw / Math.max(1, periods.length);
  const xc = (i: number) => pad.l + band * (i + 0.5);
  const groupW = Math.min(band * 0.7, 26 * series.length + 10);
  const barW = Math.max(4, groupW / series.length - 3);

  const summary = `${title}. ` + series.map((s) => {
    const vals = s.values.map((v, i) => (v === null ? null : `${fye(periods[i])}: ${fmtUnit(v, unit)}`)).filter(Boolean);
    return `${s.label}: ${vals.join(", ") || "no data"}`;
  }).join(". ");

  return (
    <figure className="chart" ref={wrap}>
      <figcaption className="chart-head">
        <span className="chart-title">{title}</span>
        <span className="legend" aria-hidden="true">
          {series.map((s, i) => (
            <span key={s.label} className="legend-item">
              <svg width="18" height="8"><line x1="1" y1="4" x2="17" y2="4" stroke={COLORS[i]} strokeWidth={kind === "bar" ? 8 : 2}
                strokeDasharray={kind === "line" ? s.dash : undefined} strokeLinecap="round" /></svg>
              {s.label}
            </span>
          ))}
        </span>
      </figcaption>
      <svg width={width} height={height} role="img" aria-label={summary} aria-describedby={tableId}
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
          const i = Math.floor((e.clientX - r.left - pad.l) / band);
          setHover(i >= 0 && i < periods.length ? i : null);
        }}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={pad.l} x2={width - pad.r} y1={y(t)} y2={y(t)} className={t === 0 ? "axis-zero" : "grid"} />
            <text x={pad.l - 8} y={y(t)} className="tick" textAnchor="end" dominantBaseline="middle">{axisLabel(t, unit)}</text>
          </g>
        ))}
        {hover !== null && <rect x={pad.l + band * hover} y={pad.t} width={band} height={ih} className="hover-band" />}
        {reference && (
          <g>
            <line x1={pad.l} x2={width - pad.r} y1={y(reference.value)} y2={y(reference.value)} className="ref-line" />
            <text x={width - pad.r} y={y(reference.value) - 6} textAnchor="end" className="ref-label">{reference.label}</text>
          </g>
        )}
        {kind === "bar" && series.map((s, si) => s.values.map((v, i) => v === null ? null : (
          <rect key={`${si}-${i}`} x={xc(i) - groupW / 2 + si * (barW + 3)} width={barW}
            y={Math.min(y(v), y(0))} height={Math.max(1, Math.abs(y(v) - y(0)))} rx={Math.min(3, barW / 2)}
            fill={COLORS[si]} className="bar" />
        )))}
        {kind === "line" && series.map((s, si) => {
          const segs: string[] = [];
          let d = "";
          s.values.forEach((v, i) => {
            if (v === null) { if (d) segs.push(d); d = ""; return; }
            d += `${d ? "L" : "M"}${xc(i)},${y(v)}`;
          });
          if (d) segs.push(d);
          return (
            <g key={s.label}>
              {segs.map((p, k) => <path key={k} d={p} fill="none" stroke={COLORS[si]} strokeWidth={2} strokeDasharray={s.dash} strokeLinejoin="round" strokeLinecap="round" />)}
              {s.values.map((v, i) => v === null ? null : (
                <circle key={i} cx={xc(i)} cy={y(v)} r={hover === i ? 4.5 : 3} fill="var(--surface)" stroke={COLORS[si]} strokeWidth={2} />
              ))}
            </g>
          );
        })}
        {periods.map((p, i) => (
          <text key={p} x={xc(i)} y={height - 8} textAnchor="middle" className="tick">{shortFye(p)}</text>
        ))}
      </svg>
      {hover !== null && (
        <div className="tooltip" style={{ left: Math.min(Math.max(xc(hover), 90), width - 90), top: 34 }} aria-hidden="true">
          <div className="tooltip-title">{fye(periods[hover])}</div>
          {series.map((s, i) => (
            <div key={s.label} className="tooltip-row">
              <span className="dot" style={{ background: COLORS[i] }} />{s.label}
              <b>{fmtUnit(s.values[hover], unit)}</b>
            </div>
          ))}
        </div>
      )}
      {caption && <p className="chart-caption">{caption}</p>}
      <table id={tableId} className="sr-only">
        <caption>{title}</caption>
        <thead><tr><th>Fiscal year end</th>{series.map((s) => <th key={s.label}>{s.label}</th>)}</tr></thead>
        <tbody>{periods.map((p, i) => (
          <tr key={p}><td>{fye(p)}</td>{series.map((s) => <td key={s.label}>{fmtUnit(s.values[i], unit)}</td>)}</tr>
        ))}</tbody>
      </table>
    </figure>
  );
}

export function Sparkline({ values, width = 88, height = 26, label }: { values: (number | null)[]; width?: number; height?: number; label: string }) {
  const nums = values.filter((v): v is number => v !== null);
  if (nums.length < 2) return <span className="spark-empty" aria-label={`${label}: not enough data`}>—</span>;
  const lo = Math.min(...nums), hi = Math.max(...nums);
  const x = (i: number) => 2 + (i / (values.length - 1)) * (width - 4);
  const y = (v: number) => height - 3 - ((v - lo) / (hi - lo || 1)) * (height - 6);
  let d = "";
  values.forEach((v, i) => { if (v === null) return; d += `${d ? "L" : "M"}${x(i)},${y(v)}`; });
  const lastI = values.map((v, i) => (v === null ? -1 : i)).filter((i) => i >= 0).pop()!;
  return (
    <svg width={width} height={height} className="spark" role="img" aria-label={label}>
      <path d={d} fill="none" stroke="var(--series-2)" strokeWidth={1.5} strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={x(lastI)} cy={y(values[lastI]!)} r={2.5} fill="var(--accent)" />
    </svg>
  );
}

/** Horizontal ranked dot plot for one metric across peers; the selected company is highlighted. */
export function RankPlot({ rows, unit, selected, onPick }: {
  rows: { ticker: string; name: string; value: number | null; note?: string }[];
  unit: Unit; selected?: string; onPick?: (ticker: string) => void;
}) {
  const [wrap, width] = useWidth<HTMLDivElement>();
  const vals = rows.map((r) => r.value).filter((v): v is number => v !== null);
  const ticks = niceTicks(Math.min(0, ...vals), Math.max(0, ...vals));
  const lo = ticks[0], hi = ticks[ticks.length - 1];
  const labelW = 74, padR = 70, rowH = 30;
  const iw = Math.max(80, width - labelW - padR);
  const x = (v: number) => labelW + ((v - lo) / (hi - lo || 1)) * iw;
  const sorted = [...vals].sort((a, b) => a - b);
  const median = sorted.length ? (sorted.length % 2 ? sorted[(sorted.length - 1) / 2] : (sorted[sorted.length / 2 - 1] + sorted[sorted.length / 2]) / 2) : null;
  const h = rows.length * rowH + 30;
  return (
    <div ref={wrap} className="rankplot">
      <svg width={width} height={h} role="img" aria-label={`Ranking: ${rows.map((r) => `${r.ticker} ${fmtUnit(r.value, unit)}`).join(", ")}`}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={x(t)} x2={x(t)} y1={4} y2={h - 22} className={t === 0 ? "axis-zero" : "grid"} />
            <text x={x(t)} y={h - 6} textAnchor="middle" className="tick">{axisLabel(t, unit)}</text>
          </g>
        ))}
        {median !== null && (
          <g>
            <line x1={x(median)} x2={x(median)} y1={4} y2={h - 22} className="median-line" />
          </g>
        )}
        {rows.map((r, i) => {
          const cy = 16 + i * rowH;
          const sel = r.ticker === selected;
          return (
            <g key={r.ticker} className={`rank-row${sel ? " selected" : ""}`} onClick={() => onPick?.(r.ticker)}>
              <text x={0} y={cy} dominantBaseline="middle" className="rank-label">{r.ticker}</text>
              {r.value === null ? (
                <text x={labelW} y={cy} dominantBaseline="middle" className="rank-na">{r.note ?? "n/a"}</text>
              ) : (
                <>
                  <line x1={x(0)} x2={x(r.value)} y1={cy} y2={cy} className="rank-stem" />
                  <circle cx={x(r.value)} cy={cy} r={sel ? 6 : 4.5} className="rank-dot" />
                  <text x={x(r.value) + (r.value >= 0 ? 10 : -10)} y={cy} dominantBaseline="middle"
                    textAnchor={r.value >= 0 ? "start" : "end"} className="rank-value">{fmtUnit(r.value, unit)}</text>
                </>
              )}
            </g>
          );
        })}
      </svg>
      {median !== null && <p className="chart-caption">Dashed line: peer median {fmtUnit(median, unit)}. Each company is measured at its own latest fiscal year end.</p>}
    </div>
  );
}
