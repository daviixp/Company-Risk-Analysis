import { Fragment, useMemo, useState } from "react";
import { api, query } from "../api";
import { RankPlot, Sparkline } from "../charts";
import { ErrorState, Loading, Segmented } from "../components";
import { metricValue, shortFye, statusLabel, usd } from "../format";
import { useResource } from "../hooks";
import type { Meta, PeerRow, Settings } from "../types";

type SortKey = string;

export function Compare({ meta, settings, current }: { meta: Meta; settings: Settings; current?: string }) {
  const qs = query(settings, meta.default_thresholds);
  const peers = useResource(`peers?${qs}`, (signal) => api.peers(qs, signal));
  const [sector, setSector] = useState("All");
  const [metric, setMetric] = useState("fcf_margin");
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "fcf_margin", desc: true });

  const rows = useMemo(() => (peers.data?.rows ?? []).filter((r) => sector === "All" || r.company.sector === sector), [peers.data, sector]);
  const sectors = ["All", ...Array.from(new Set((peers.data?.rows ?? []).map((r) => r.company.sector)))];
  const def = meta.metrics.find((m) => m.metric_id === metric)!;

  const val = (r: PeerRow, key: SortKey): number | null => {
    if (key === "revenue") return r.revenue ?? null;
    if (key === "flags") return r.flags?.length ?? null;
    const m = r.metrics?.[key];
    return m?.status === "ok" ? m.value : null;
  };
  const sorted = [...rows].sort((x, y) => {
    const a = val(x, sort.key), b = val(y, sort.key);
    if (a === null) return 1;
    if (b === null) return -1;
    return sort.desc ? b - a : a - b;
  });
  const ranked = [...rows].filter((r) => !r.error).sort((x, y) => (val(y, metric) ?? -Infinity) - (val(x, metric) ?? -Infinity));

  const go = (t: string, ev?: string) => { window.location.hash = `#/company/${t}/overview${ev ? `?ev=${ev}` : ""}`; };
  const header = (key: SortKey, label: string) => (
    <th className="right">
      <button type="button" className={`sort${sort.key === key ? " on" : ""}`} aria-sort={sort.key === key ? (sort.desc ? "descending" : "ascending") : "none"}
        onClick={() => setSort({ key, desc: sort.key === key ? !sort.desc : true })}>
        {label}{sort.key === key ? (sort.desc ? " ↓" : " ↑") : ""}
      </button>
    </th>
  );

  return (
    <main className="page">
      <header className="page-hero">
        <div className="eyebrow">Peer comparison</div>
        <h1 className="display">Compare</h1>
        <p className="lede">Fifteen companies, one methodology. Each is measured at <b>its own latest fiscal year end</b>, so periods differ by up to eleven months. Read the FYE column before comparing.</p>
      </header>

      {peers.loading && <Loading label="Loading fifteen companies from SEC EDGAR. The first load can take about twenty seconds; after that it's cached." />}
      {peers.error && <ErrorState error={peers.error} onRetry={peers.reload} />}
      {peers.data && (
        <>
          <div className="toolbar">
            <Segmented label="Sector" size="sm" value={sector} onChange={setSector} options={sectors.map((s) => ({ value: s, label: s }))} />
          </div>

          <section className="panel">
            <div className="row-between wrap">
              <h3 className="panel-title">Ranked by {def.name.toLowerCase()}</h3>
              <label className="field inline">
                <span className="sr-only">Metric to rank</span>
                <select value={metric} onChange={(e) => setMetric(e.target.value)}>
                  {meta.metrics.map((m) => <option key={m.metric_id} value={m.metric_id}>{m.name}</option>)}
                </select>
              </label>
            </div>
            <p className="fine">{def.formula}. {def.limitations}</p>
            <RankPlot unit={def.unit} selected={current} onPick={(t) => go(t)}
              rows={ranked.map((r) => ({ ticker: r.company.ticker, name: r.company.name, value: val(r, metric),
                note: r.metrics?.[metric] ? statusLabel(r.metrics[metric].status) : "n/a" }))} />
          </section>

          <section className="panel">
            <h3 className="panel-title">All metrics, latest fiscal year</h3>
            <p className="fine">Select a value to open that company's evidence. Sorting puts unavailable values last.</p>
            <div className="table-wrap">
              <table className="table peers-table">
                <thead>
                  <tr>
                    <th>Company</th><th>FYE</th>
                    {header("revenue", "Revenue")}
                    {meta.metrics.map((m) => <Fragment key={m.metric_id}>{header(m.metric_id, m.name)}</Fragment>)}
                    {header("flags", "Flags")}
                    <th className="right">5-yr FCF margin</th>
                  </tr>
                </thead>
                <tbody>
                  {sorted.map((r) => (
                    <tr key={r.company.ticker} className={r.company.ticker === current ? "current" : undefined}>
                      <th scope="row">
                        <button type="button" className="company-cell" onClick={() => go(r.company.ticker)}>
                          <b>{r.company.ticker}</b><span>{r.company.name}</span>
                        </button>
                      </th>
                      {r.error ? <td colSpan={meta.metrics.length + 4} className="muted">{typeof r.error === "string" ? r.error : r.error.message}</td> : (
                        <>
                          <td className="nowrap">{shortFye(r.period_end!)}</td>
                          <td className="right num">{usd(r.revenue, 1)}</td>
                          {meta.metrics.map((m) => {
                            const x = r.metrics?.[m.metric_id];
                            return (
                              <td key={m.metric_id} className="right">
                                {x && <button type="button" className={`cell-btn${x.status === "ok" ? "" : " na"}`} onClick={() => go(r.company.ticker, x.id)}
                                  title={x.reason ?? undefined}>{x.status === "ok" ? metricValue(x.value, m.unit) : statusLabel(x.status)}</button>}
                              </td>
                            );
                          })}
                          <td className="right num">{r.flags?.length ? <span className="flag-count">{r.flags.length}</span> : <span className="muted">0</span>}</td>
                          <td className="right"><Sparkline label={`${r.company.ticker} free cash flow margin, five years`} values={(r.series?.fcf_margin ?? []).map((p) => p.value)} /></td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="fine">A flag count measures how many screening rules fired, not how risky a company is. Zero flags is not a finding of low risk.</p>
          </section>
        </>
      )}
    </main>
  );
}
