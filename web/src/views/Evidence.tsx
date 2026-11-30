import { useMemo, useState } from "react";
import { download, query } from "../api";
import { Icon, Pill, Segmented } from "../components";
import { EvidenceContent } from "../evidence";
import { fye, shortFye, statusLabel, usdFull } from "../format";
import { useWorkspace } from "../workspace";

export function Evidence() {
  const { analysis: a, meta, settings, openEvidence } = useWorkspace();
  const [metric, setMetric] = useState(meta.metrics[0].metric_id);
  const [period, setPeriod] = useState(a.periods[a.periods.length - 1]);
  const [filter, setFilter] = useState("");
  const facts = useMemo(() => Object.values(a.facts).sort((x, y) => (x.fact_id.split(":").pop()! + x.label).localeCompare(y.fact_id.split(":").pop()! + y.label)), [a]);
  const shown = facts.filter((f) => !filter || `${f.label} ${f.tag} ${f.fact_id}`.toLowerCase().includes(filter.toLowerCase()));

  return (
    <div className="view">
      <p className="intro">Every number traces to an XBRL tag, a fiscal period and a filing accession, with a calculation you can rerun yourself.</p>
      <div className="evidence-picker">
        <label className="field">
          <span>Metric</span>
          <select value={metric} onChange={(e) => setMetric(e.target.value)}>
            {meta.metrics.map((d) => <option key={d.metric_id} value={d.metric_id}>{d.name}</option>)}
          </select>
        </label>
        <Segmented label="Fiscal year" size="sm" value={period} onChange={setPeriod}
          options={[...a.periods].reverse().map((p) => ({ value: p, label: shortFye(p) }))} />
      </div>
      <section className="panel evidence-panel"><EvidenceContent id={`M:${metric}:${period}`} /></section>

      <section className="panel">
        <div className="row-between wrap">
          <div>
            <h3 className="panel-title">All extracted facts</h3>
            <p className="fine">{facts.length} inputs with tags, periods, filings and selection notes. Empty value = missing or withheld, never zero.</p>
          </div>
          <div className="row-gap">
            <label className="search">
              <Icon name="search" size={16} />
              <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter facts" aria-label="Filter facts" />
            </label>
            <button type="button" className="btn" onClick={() => download(`/api/facts/${a.company.ticker}.csv?${query(settings, meta.default_thresholds)}`, `${a.company.ticker}_facts.csv`)}>
              <Icon name="download" size={15} /> CSV
            </button>
          </div>
        </div>
        <div className="table-wrap tall">
          <table className="table">
            <thead><tr><th>Fact</th><th>Fiscal year</th><th className="right">Value (USD)</th><th>Status</th><th>Tag</th><th>Accession</th></tr></thead>
            <tbody>
              {shown.map((f) => (
                <tr key={f.fact_id}>
                  <td><button type="button" className="link-btn" onClick={() => openEvidence(f.fact_id)}>{f.label}</button></td>
                  <td className="nowrap">{shortFye(f.fact_id.split(":").pop()!)}</td>
                  <td className="right num">{f.status === "ok" ? usdFull(f.value) : ""}</td>
                  <td>{f.status === "ok" ? (f.derived_from.length ? <Pill kind="review">Derived</Pill> : <span className="muted small">Reported</span>) : <Pill kind="review">{statusLabel(f.status)}</Pill>}</td>
                  <td><code className="small">{f.taxonomy === "derived" ? "derived" : f.tag || "—"}</code></td>
                  <td><code className="small">{f.accession}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <h3 className="panel-title">Data-quality issues <span className="count">{a.issues.length}</span></h3>
        {a.issues.length === 0 ? <p className="muted">No conflicts, restatements, amendments or tag changes in these years.</p> : (
          <ul className="issue-list">
            {a.issues.map((i, k) => (
              <li key={k}>
                <Pill kind={i.severity === "warning" ? "review" : "neutral"}>{i.category.replace("_", " ")}</Pill>
                <span>{i.message}</span>
                {i.period_end && <span className="muted small nowrap">{fye(i.period_end)}</span>}
              </li>
            ))}
          </ul>
        )}
        <details className="disclosure">
          <summary>Source documents and SHA-256 hashes</summary>
          <ul className="plain-list">
            {a.source.documents.map((d) => (
              <li key={d.sha256 + d.label}>
                <b>{d.label}</b> · retrieved {d.retrieved_at}{d.from_cache ? " (cache)" : ""}<br />
                <code className="small break">{d.sha256}</code>
                {d.url && <> · <a href={d.url} target="_blank" rel="noreferrer">source</a></>}
              </li>
            ))}
          </ul>
          <p className="fine">Hashes of the exact response bytes, so an exported bundle can prove which SEC response it used.</p>
        </details>
      </section>
    </div>
  );
}
