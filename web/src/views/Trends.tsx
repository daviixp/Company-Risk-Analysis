import { Chart } from "../charts";
import { metricValue, shortFye, statusLabel } from "../format";
import { factAt, metricAt, metricDef, useWorkspace } from "../workspace";

export function Trends() {
  const { analysis: a, meta, openEvidence } = useWorkspace();
  const m = (id: string) => a.periods.map((p) => { const x = metricAt(a, id, p); return x?.status === "ok" ? x.value : null; });
  const f = (key: string) => a.periods.map((p) => { const x = factAt(a, key, p); return x?.status === "ok" ? x.value : null; });
  const derivedYears = a.periods.filter((p) => factAt(a, "total_liabilities", p)?.derived_from.length);
  const t = a.thresholds.current_ratio_min;

  return (
    <div className="view">
      <p className="intro">Dollars, percentages and multiples are never mixed on one axis. Scales start at zero. A gap means the value is unavailable for that year; nothing is drawn as zero.</p>
      <div className="grid-2">
        <section className="panel"><Chart kind="bar" unit="usd" title="Revenue and net income" periods={a.periods}
          series={[{ label: "Revenue", values: f("revenue") }, { label: "Net income", values: f("net_income") }]} /></section>
        <section className="panel"><Chart kind="bar" unit="usd" title="Operating cash flow, capex and free cash flow" periods={a.periods}
          series={[{ label: "Operating cash flow", values: f("operating_cash_flow") }, { label: "Capex", values: f("capex") },
            { label: "Free cash flow", values: f("free_cash_flow") }]} /></section>
        <section className="panel"><Chart kind="line" unit="%" title="Margins" periods={a.periods}
          series={[{ label: "Net margin", values: m("net_margin") }, { label: "OCF margin", values: m("ocf_margin"), dash: "6 4" },
            { label: "FCF margin", values: m("fcf_margin"), dash: "2 4" }]} /></section>
        <section className="panel"><Chart kind="line" unit="%" title="Revenue growth" periods={a.periods}
          series={[{ label: "Revenue growth", values: m("revenue_growth") }]} caption="Each year compares revenue with the prior-year column of the same 10-K." /></section>
        <section className="panel"><Chart kind="line" unit="x" title="Liquidity" periods={a.periods}
          reference={{ value: t, label: `Review line ${t}×` }}
          series={[{ label: "Current ratio", values: m("current_ratio") }, { label: "Cash ratio", values: m("cash_ratio"), dash: "6 4" }]} /></section>
        <section className="panel"><Chart kind="line" unit="x" title="Leverage multiples" periods={a.periods}
          series={[{ label: "Liabilities / equity", values: m("liabilities_to_equity") }, { label: "Debt / equity", values: m("debt_to_equity"), dash: "6 4" }]}
          caption="Blank when equity is zero or negative: the ratio would be misleading." /></section>
      </div>
      <section className="panel">
        <Chart kind="line" unit="%" title="Liabilities to assets" periods={a.periods} height={220}
          series={[{ label: "Liabilities / assets", values: m("liabilities_to_assets") }]}
          caption={derivedYears.length ? `Total liabilities derived from the balance-sheet identity for ${derivedYears.length} of ${a.periods.length} years (the company does not tag a total). Liabilities are not debt.` : "Liabilities include operating items and are not the same as debt."} />
      </section>

      <section className="panel">
        <h3 className="panel-title">Every metric, every year</h3>
        <p className="fine">Select a value to see its evidence. Empty cells are unavailable or not meaningful, never zero.</p>
        <div className="table-wrap">
          <table className="table metrics-table">
            <thead><tr><th>Metric</th>{a.periods.map((p) => <th key={p} className="right">{shortFye(p)}</th>)}</tr></thead>
            <tbody>
              {meta.metrics.map((d) => (
                <tr key={d.metric_id}>
                  <th scope="row">{d.name}</th>
                  {a.periods.map((p) => {
                    const x = metricAt(a, d.metric_id, p);
                    return (
                      <td key={p} className="right">
                        {x && <button type="button" className={`cell-btn${x.status === "ok" ? "" : " na"}`} onClick={() => openEvidence(x.id)}
                          title={x.status === "ok" ? undefined : x.reason ?? undefined}>
                          {x.status === "ok" ? metricValue(x.value, metricDef(meta, d.metric_id).unit) : statusLabel(x.status)}
                        </button>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
