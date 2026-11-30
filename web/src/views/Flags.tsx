import { Icon, Pill } from "../components";
import { fye, shortFye } from "../format";
import { ruleDef, triggerText, useWorkspace } from "../workspace";

export function Flags() {
  const { analysis: a, meta, openEvidence } = useWorkspace();
  const hits = a.rules.filter((r) => r.status === "triggered").sort((x, y) => y.period_end.localeCompare(x.period_end));
  const ne = a.rules.filter((r) => r.status === "not_evaluable");

  return (
    <div className="view">
      <p className="intro">
        {meta.rules.length} transparent rules mark changes worth investigating. There is deliberately no overall risk score:
        it would hide which signal fired and would let missing data look safe.
      </p>

      <section className="panel">
        <h3 className="panel-title">Results by fiscal year</h3>
        <p className="fine"><span className="sym sym-hit">▲</span> fired · <span className="sym">–</span> evaluated, did not fire · <span className="sym sym-na">?</span> could not be evaluated</p>
        <div className="table-wrap">
          <table className="table grid-table">
            <thead><tr><th>Rule</th>{a.periods.map((p) => <th key={p} className="center">{shortFye(p)}</th>)}</tr></thead>
            <tbody>
              {meta.rules.map((d) => (
                <tr key={d.rule_id}>
                  <th scope="row">{d.name}</th>
                  {a.periods.map((p) => {
                    const r = a.rules.find((x) => x.rule_id === d.rule_id && x.period_end === p);
                    if (!r) return <td key={p} />;
                    const label = r.status === "triggered" ? "▲" : r.status === "not_evaluable" ? "?" : "–";
                    return (
                      <td key={p} className={`center cell-${r.status}`}>
                        <button type="button" className="cell-btn" onClick={() => openEvidence(r.id)}
                          aria-label={`${d.name}, ${fye(p)}: ${r.status.replace("_", " ")}`}>{label}</button>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <h3 className="section-title">Flags to investigate <span className="count">{hits.length}</span></h3>
      {hits.length === 0 && <p className="muted">No rule fired in the selected years. Coverage gaps below still apply.</p>}
      <div className="flag-cards">
        {hits.map((r) => {
          const d = ruleDef(meta, r.rule_id);
          return (
            <article key={r.id} className="flag-card">
              <header className="row-between">
                <span className="row-gap"><Pill kind="review">Review</Pill><b>{d.name}</b></span>
                <span className="muted small">{fye(r.period_end)}</span>
              </header>
              <p className="flag-detail num">{r.detail}</p>
              <dl className="deflist compact">
                <dt>Trigger</dt><dd>{triggerText(meta, r.rule_id, a.thresholds)}</dd>
                <dt>Why it matters</dt><dd>{d.why}</dd>
                <dt>Caveat</dt><dd>{d.caveat}</dd>
                <dt>Next step</dt><dd>{d.question}</dd>
              </dl>
              <button type="button" className="link-btn" onClick={() => openEvidence(r.id)}>Show the evidence <Icon name="chevron" size={14} /></button>
            </article>
          );
        })}
      </div>

      <details className="panel disclosure">
        <summary>Not evaluable ({ne.length}): gaps in coverage, not passes</summary>
        <ul className="plain-list">
          {ne.map((r) => <li key={r.id}><b>{ruleDef(meta, r.rule_id).name}</b>, {fye(r.period_end)}: <span className="muted">{r.detail}</span></li>)}
        </ul>
      </details>
    </div>
  );
}
