import { Chart } from "../charts";
import { Icon, Pill } from "../components";
import { delta, fye, metricValue, pct, statusLabel, usd } from "../format";
import { factAt, metricAt, metricDef, ruleDef, useWorkspace } from "../workspace";

const KPIS = ["net_margin", "fcf_margin", "current_ratio", "debt_to_equity", "liabilities_to_assets"];

export function Lede() {
  const { analysis: a, meta } = useWorkspace();
  const cur = a.periods[a.periods.length - 1], prev = a.periods[a.periods.length - 2];
  const parts: React.ReactNode[] = [];
  const g = metricAt(a, "revenue_growth", cur), rev = factAt(a, "revenue", cur);
  if (g?.status === "ok" && rev?.status === "ok") {
    parts.push(<>revenue {g.value! >= 0 ? "grew" : "declined"} <b>{pct(Math.abs(g.value!))}</b> to <b>{usd(rev.value)}</b></>);
  }
  const nm = metricAt(a, "net_margin", cur), nm0 = metricAt(a, "net_margin", prev);
  if (nm?.status === "ok") parts.push(<>net margin was <b>{pct(nm.value)}</b>{nm0?.status === "ok" ? ` (${delta(nm.value! - nm0.value!, "%")})` : ""}</>);
  const fcf = factAt(a, "free_cash_flow", cur);
  if (fcf?.status === "ok") parts.push(<>free cash flow was <b>{usd(fcf.value)}</b></>);
  const hits = a.rules.filter((r) => r.period_end === cur && r.status === "triggered");
  const gaps = a.rules.filter((r) => r.period_end === cur && r.status === "not_evaluable").length;
  return (
    <p className="lede">
      In the fiscal year ended <span className="nowrap">{fye(cur).replace("FYE ", "")}</span>,{" "}
      {parts.length ? parts.map((p, i) => <span key={i}>{i > 0 && (i === parts.length - 1 ? ", and " : ", ")}{p}</span>) : "key inputs were unavailable"}.{" "}
      {hits.length
        ? <>{hits.length} screening rule{hits.length > 1 ? "s" : ""} flagged for review: {hits.map((h) => ruleDef(meta, h.rule_id).name.toLowerCase()).join(", ")}.</>
        : <>No screening rule fired, which is not a finding of low risk.</>}
      {gaps > 0 && <span className="muted"> {gaps} check{gaps > 1 ? "s" : ""} could not be evaluated.</span>}
    </p>
  );
}

function Kpi({ metricId }: { metricId: string | null }) {
  const { analysis: a, meta, openEvidence } = useWorkspace();
  const cur = a.periods[a.periods.length - 1], prev = a.periods[a.periods.length - 2];
  if (metricId === null) {
    const rev = factAt(a, "revenue", cur), g = metricAt(a, "revenue_growth", cur);
    return (
      <button type="button" className="kpi" onClick={() => g && openEvidence(g.id)} aria-label={`Revenue ${usd(rev?.value)}. Show the evidence`}>
        <span className="kpi-label">Revenue</span>
        <span className="kpi-value">{rev?.status === "ok" ? usd(rev.value) : "—"}</span>
        <span className="kpi-delta">{g?.status === "ok" ? <><Arrow d={g.value!} /> {pct(g.value)} growth</> : "Growth unavailable"}</span>
        <span className="kpi-more">Evidence <Icon name="chevron" size={13} /></span>
      </button>
    );
  }
  const d = metricDef(meta, metricId), m = metricAt(a, metricId, cur), m0 = metricAt(a, metricId, prev);
  const ok = m?.status === "ok";
  const change = ok && m0?.status === "ok" ? m.value! - m0.value! : null;
  return (
    <button type="button" className="kpi" onClick={() => m && openEvidence(m.id)} aria-label={`${d.name} ${ok ? metricValue(m!.value, d.unit) : statusLabel(m?.status ?? "")}. Show the evidence`}>
      <span className="kpi-label">{d.name}</span>
      <span className={`kpi-value${ok ? "" : " na"}`}>{ok ? metricValue(m!.value, d.unit) : statusLabel(m?.status ?? "unavailable")}</span>
      <span className="kpi-delta">
        {change !== null ? <><Arrow d={change} /> {delta(change, d.unit)} vs {fye(prev).replace("FYE ", "")}</> : ok ? "No valid prior-year comparison" : "See evidence for why"}
      </span>
      <span className="kpi-more">Evidence <Icon name="chevron" size={13} /></span>
    </button>
  );
}

function Arrow({ d }: { d: number }) {
  return <span className="arrow"><Icon name={d > 0 ? "up" : d < 0 ? "downArrow" : "flat"} size={12} /></span>;
}

export function Overview() {
  const { analysis: a, meta, openEvidence } = useWorkspace();
  const cur = a.periods[a.periods.length - 1];
  const hits = a.rules.filter((r) => r.status === "triggered").sort((x, y) => y.period_end.localeCompare(x.period_end));
  const cov = a.coverage;
  const warnings = a.issues.filter((i) => i.severity === "warning").length;
  const series = (key: string) => a.periods.map((p) => { const f = factAt(a, key, p); return f?.status === "ok" ? f.value : null; });

  return (
    <div className="view">
      <Lede />
      <section className="kpis" aria-label={`Key metrics, ${fye(cur)}`}>
        <Kpi metricId={null} />
        {KPIS.map((k) => <Kpi key={k} metricId={k} />)}
      </section>
      <p className="fine">All values for {fye(cur)}. Changes are in percentage points (pp) for margins and shares, × for multiples. Select any number to see its evidence.</p>

      <div className="grid-2">
        <section className="panel">
          <Chart kind="bar" unit="usd" title="Revenue, net income and free cash flow" periods={a.periods} height={300}
            series={[{ label: "Revenue", values: series("revenue") }, { label: "Net income", values: series("net_income") },
              { label: "Free cash flow", values: series("free_cash_flow") }]} />
        </section>
        <section className="panel">
          <h3 className="panel-title">Needs review</h3>
          {hits.length === 0 ? (
            <p className="muted">No rule fired in these years. That is not evidence of low risk: the rules cover {meta.rules.length} numerical signals and some checks may not be evaluable.</p>
          ) : (
            <ul className="flag-list">
              {hits.slice(0, 5).map((r) => (
                <li key={r.id}>
                  <button type="button" className="flag-row" onClick={() => openEvidence(r.id)}>
                    <span className="flag-dot" aria-hidden="true" />
                    <span className="flag-text"><b>{ruleDef(meta, r.rule_id).name}</b><span>{fye(r.period_end)} · {r.detail}</span></span>
                    <Icon name="chevron" size={15} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          {hits.length > 5 && <a className="link" href={`#/company/${a.company.ticker}/flags`}>All {hits.length} flags</a>}
          <h3 className="panel-title spaced">Coverage</h3>
          <Meter label="Metric values computed" n={cov.metrics_computed} total={cov.metrics_total} />
          <Meter label="Rule checks evaluable" n={cov.rules_evaluated} total={cov.rules_total} />
          <p className="fine">
            {warnings ? `${warnings} data-quality warning${warnings > 1 ? "s" : ""}` : "No data-quality warnings"}. Checks that can't be evaluated are gaps, not passes.
          </p>
        </section>
      </div>

      <section className="panel">
        <h3 className="panel-title">Source filings</h3>
        <p className="fine">Original 10-K filings in this window. Each accession is verified against the SEC submissions index before a link is shown.</p>
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th>Fiscal year end</th><th>Form</th><th>Accession</th><th>Filed</th><th>Index</th><th className="right">Source</th></tr></thead>
            <tbody>
              {[...a.filings].reverse().map((f) => (
                <tr key={f.accession}>
                  <td>{fye(f.period_end)}</td><td>{f.form}</td><td><code>{f.accession}</code></td><td>{f.filed}</td>
                  <td>{f.verified ? <Pill kind="ok">Verified</Pill> : <Pill kind="review">Not found</Pill>}</td>
                  <td className="right">{f.index_url ? <a href={f.index_url} target="_blank" rel="noreferrer">Open <Icon name="external" size={13} /></a> : <span className="muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

export function Meter({ label, n, total }: { label: string; n: number; total: number }) {
  return (
    <div className="meter">
      <div className="meter-row"><span>{label}</span><b className="num">{n} of {total}</b></div>
      <div className="meter-bar" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={total} aria-valuenow={n}>
        <span style={{ width: `${total ? (100 * n) / total : 0}%` }} />
      </div>
    </div>
  );
}
