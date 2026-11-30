import { useState } from "react";
import { EvidenceId, Icon, Pill } from "./components";
import { fye, metricValue, statusLabel, usdFull } from "./format";
import type { Fact } from "./types";
import { filingFor, metricDef, ruleDef, triggerText, useWorkspace } from "./workspace";

/** Resolves any evidence id (M:, F:, R:) to its panel. */
export function EvidenceContent({ id }: { id: string }) {
  const kind = id.slice(0, 2);
  if (kind === "M:") return <MetricEvidence id={id} />;
  if (kind === "F:") return <FactEvidence id={id} />;
  if (kind === "R:") return <RuleEvidence id={id} />;
  return <p className="muted">Unknown evidence id <code>{id}</code>.</p>;
}

function isCaveat(n: string) {
  return /CONFLICT|assumed|Not computed|No |Ignored|unavailable|includes|fallback|Preferred tag|may /i.test(n);
}

function Notes({ notes, label }: { notes: string[]; label?: string }) {
  if (!notes.length) return null;
  return (
    <div className="notes">
      {notes.map((n, i) => (
        <div key={i} className={`callout ${isCaveat(n) ? "callout-review" : "callout-info"}`}>
          {label && <b>{label}: </b>}{n}
        </div>
      ))}
    </div>
  );
}

function InputTile({ role, fact }: { role: string; fact: Fact }) {
  const { openEvidence } = useWorkspace();
  const period = fact.period_start ? `${fact.period_start} → ${fact.period_end}` : `at ${fact.period_end}`;
  return (
    <div className="tile">
      <div className="tile-role">{role}</div>
      <div className="tile-label">{fact.label}</div>
      <div className={`tile-value${fact.status === "ok" ? "" : " tile-na"}`}>
        {fact.status === "ok" ? usdFull(fact.value) : statusLabel(fact.status)}
      </div>
      <div className="tile-meta">
        <code>{fact.taxonomy === "derived" ? "derived" : `${fact.taxonomy}:${fact.tag || "—"}`}</code>
        <span>{period} · {fact.unit}</span>
        <span>{fact.form} <code>{fact.accession}</code></span>
      </div>
      <button type="button" className="link-btn" onClick={() => openEvidence(fact.fact_id)}>
        Fact detail <Icon name="chevron" size={14} />
      </button>
    </div>
  );
}

function SourceLinks({ period }: { period: string }) {
  const { analysis } = useWorkspace();
  const f = filingFor(analysis, period);
  if (analysis.company.synthetic) {
    return <div className="callout callout-synthetic"><b>Synthetic demo.</b> No SEC filing exists for this fictional company, so no source link is shown.</div>;
  }
  if (!f?.index_url) return <div className="callout callout-review">Filing not found in the SEC submissions index, so no verified link is shown.</div>;
  return (
    <div className="source-links">
      <a className="btn" href={f.index_url} target="_blank" rel="noreferrer">SEC filing index <Icon name="external" size={15} /></a>
      {f.viewer_url && <a className="btn" href={f.viewer_url} target="_blank" rel="noreferrer">Inline XBRL viewer <Icon name="external" size={15} /></a>}
      <span className="muted small">{f.form} {f.accession}, filed {f.filed}. Links come from the verified SEC index, never from a model.</span>
    </div>
  );
}

function MetricEvidence({ id }: { id: string }) {
  const { analysis: a, meta } = useWorkspace();
  const m = a.metrics.find((x) => x.id === id);
  const [copied, setCopied] = useState(false);
  if (!m) return <p className="muted">This metric is not part of the current analysis.</p>;
  const d = metricDef(meta, m.metric_id);
  const inputs = m.inputs.map((i) => ({ role: i.role.split(":")[0], fact: a.facts[i.fact_id] })).filter((i) => i.fact);
  const tail = m.metric_id === "revenue_growth" ? " − 1" : "";
  const code = m.calculation && inputs.length === 2 ? [
    `numerator = ${inputs[0].fact.value?.toLocaleString("en-US").replace(/,/g, "_")}    # ${inputs[0].fact.taxonomy}:${inputs[0].fact.tag}, ${inputs[0].fact.period_end}, ${inputs[0].fact.accession}`,
    `denominator = ${inputs[1].fact.value?.toLocaleString("en-US").replace(/,/g, "_")}  # ${inputs[1].fact.taxonomy}:${inputs[1].fact.tag}, ${inputs[1].fact.period_end}, ${inputs[1].fact.accession}`,
    `print(numerator / denominator${tail.replace("−", "-")})  # ${m.calculation.split("= ").pop()}`,
  ].join("\n") : null;
  const derived = inputs.filter((i) => i.fact.derived_from.length);

  return (
    <article className="evidence">
      <header className="ev-head">
        <div>
          <div className="eyebrow">{d.category} · {fye(m.period_end)}</div>
          <h2 className="ev-title">{d.name}</h2>
          <div className="row-gap">
            <Pill kind={m.status === "ok" ? "ok" : "review"}>{m.status === "ok" ? "Computed" : statusLabel(m.status)}</Pill>
            <EvidenceId id={m.id} />
          </div>
        </div>
        <div className={`ev-value${m.status === "ok" ? "" : " na"}`}>{m.status === "ok" ? metricValue(m.value, d.unit) : "No value"}</div>
      </header>

      {m.status !== "ok" && <div className="callout callout-review"><b>Not computed.</b> {m.reason}</div>}

      {inputs.length === 2 && (
        <div className="equation" aria-label="Calculation">
          <InputTile role="Numerator" fact={inputs[0].fact} />
          <span className="op" aria-hidden="true">÷</span>
          <InputTile role="Denominator" fact={inputs[1].fact} />
          <span className="op" aria-hidden="true">{tail} =</span>
          <span className="result">{m.status === "ok" ? metricValue(m.value, d.unit) : "—"}</span>
        </div>
      )}

      <dl className="deflist">
        <dt>Formula</dt><dd><code className="formula">{d.formula}</code></dd>
        <dt>Definition</dt><dd>{d.definition}</dd>
        <dt>Reading it</dt><dd>{d.interpretation}</dd>
        <dt>Limitations</dt><dd>{d.limitations}</dd>
      </dl>

      {derived.map(({ fact }) => <DerivedBlock key={fact.fact_id} fact={fact} />)}
      {inputs.map(({ fact }) => <Notes key={fact.fact_id} notes={fact.notes} label={fact.label} />)}
      <Notes notes={m.notes} label="Calculation note" />

      {code && (
        <section className="reproduce">
          <div className="section-label row-between">
            <span>Reproduce it</span>
            <button type="button" className="link-btn" onClick={() => { navigator.clipboard?.writeText(code); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
          <pre><code>{code}</code></pre>
        </section>
      )}
      <SourceLinks period={m.period_end} />
    </article>
  );
}

function DerivedBlock({ fact }: { fact: Fact }) {
  const { analysis: a, openEvidence } = useWorkspace();
  return (
    <div className="callout callout-review derived">
      <b>{fact.label} is derived</b> from facts in the same filing:
      <code className="formula block">{fact.formula}</code>
      <ul className="components">
        {fact.derived_from.map((cid) => {
          const c = a.facts[cid];
          return (
            <li key={cid}>
              <button type="button" className="link-btn" onClick={() => openEvidence(cid)}>{c?.label ?? cid}</button>
              <span className="num">{usdFull(c?.value)}</span>
              <code>{c?.tag}</code>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function FactEvidence({ id }: { id: string }) {
  const { analysis: a } = useWorkspace();
  const f = a.facts[id];
  if (!f) return <p className="muted">This fact is not part of the current analysis.</p>;
  const period = f.period_start ? `${f.period_start} → ${f.period_end}` : `at ${f.period_end}`;
  return (
    <article className="evidence">
      <header className="ev-head">
        <div>
          <div className="eyebrow">Extracted fact · {fye(id.split(":").pop())}</div>
          <h2 className="ev-title">{f.label}</h2>
          <div className="row-gap"><Pill kind={f.status === "ok" ? "ok" : "review"}>{statusLabel(f.status)}</Pill><EvidenceId id={f.fact_id} /></div>
        </div>
        <div className={`ev-value${f.status === "ok" ? "" : " na"}`}>{f.status === "ok" ? usdFull(f.value) : statusLabel(f.status)}</div>
      </header>
      <dl className="deflist">
        <dt>XBRL tag</dt><dd><code>{f.taxonomy === "derived" ? "Derived from other facts" : `${f.taxonomy}:${f.tag || "none found"}`}</code></dd>
        <dt>Period</dt><dd>{period}</dd>
        <dt>Unit</dt><dd>{f.unit}</dd>
        <dt>Filing</dt><dd>{f.form} <code>{f.accession}</code>{f.filed ? `, filed ${f.filed}` : ""}</dd>
        <dt>API fy / fp</dt><dd>{f.api_fy ?? "—"} / {f.api_fp ?? "—"} <span className="muted">(shown for transparency; never used to select periods)</span></dd>
        {f.concept_url && <><dt>Concept data</dt><dd><a href={f.concept_url} target="_blank" rel="noreferrer">SEC companyconcept API <Icon name="external" size={13} /></a></dd></>}
      </dl>
      {f.derived_from.length > 0 && <DerivedBlock fact={f} />}
      <Notes notes={f.notes} />
      <SourceLinks period={id.split(":").pop()!} />
    </article>
  );
}

function RuleEvidence({ id }: { id: string }) {
  const { analysis: a, meta, openEvidence } = useWorkspace();
  const r = a.rules.find((x) => x.id === id);
  if (!r) return <p className="muted">This rule result is not part of the current analysis.</p>;
  const d = ruleDef(meta, r.rule_id);
  return (
    <article className="evidence">
      <header className="ev-head">
        <div>
          <div className="eyebrow">Screening rule · {fye(r.period_end)}</div>
          <h2 className="ev-title">{d.name}</h2>
          <div className="row-gap">
            <Pill kind={r.status === "triggered" ? "review" : "neutral"}>{statusLabel(r.status)}</Pill>
            <EvidenceId id={r.id} />
          </div>
        </div>
      </header>
      <dl className="deflist">
        <dt>Observed</dt><dd className="num">{r.detail}</dd>
        <dt>Trigger</dt><dd>{triggerText(meta, r.rule_id, a.thresholds)}</dd>
        <dt>Why it matters</dt><dd>{d.why}</dd>
        <dt>Caveat</dt><dd>{d.caveat}</dd>
        <dt>Next step</dt><dd>{d.question}</dd>
      </dl>
      <div className="section-label">Supporting evidence</div>
      <ul className="evidence-list">
        {r.evidence_ids.map((eid) => (
          <li key={eid}><button type="button" className="link-btn" onClick={() => openEvidence(eid)}>{describe(a, meta, eid)}</button> <code className="eid">{eid}</code></li>
        ))}
      </ul>
      <SourceLinks period={r.period_end} />
    </article>
  );
}

export function describe(a: ReturnType<typeof useWorkspace>["analysis"], meta: ReturnType<typeof useWorkspace>["meta"], eid: string): string {
  if (eid.startsWith("F:")) {
    const f = a.facts[eid];
    return f ? `${f.label}: ${f.status === "ok" ? usdFull(f.value) : statusLabel(f.status)}` : eid;
  }
  if (eid.startsWith("M:")) {
    const m = a.metrics.find((x) => x.id === eid);
    if (!m) return eid;
    const d = metricDef(meta, m.metric_id);
    return `${d.name}: ${m.status === "ok" ? metricValue(m.value, d.unit) : statusLabel(m.status)}`;
  }
  const r = a.rules.find((x) => x.id === eid);
  return r ? `${ruleDef(meta, r.rule_id).name}: ${statusLabel(r.status)}` : eid;
}
