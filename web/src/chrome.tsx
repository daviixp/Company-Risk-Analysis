import { useEffect, useMemo, useRef, useState } from "react";
import { Icon, Segmented, Sheet } from "./components";
import type { Company, Meta, Settings } from "./types";

/** Command palette for switching companies: ⌘K / Ctrl+K, type to filter, arrows + Enter to open. */
export function CompanyPalette({ open, onClose, companies, liveAvailable, onPick }: {
  open: boolean; onClose: () => void; companies: Company[]; liveAvailable: boolean; onPick: (t: string) => void;
}) {
  const [q, setQ] = useState("");
  const [i, setI] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const list = useMemo(() => companies.filter((c) =>
    `${c.ticker} ${c.name} ${c.sector}`.toLowerCase().includes(q.toLowerCase())), [companies, q]);
  useEffect(() => { if (open) { setQ(""); setI(0); setTimeout(() => input.current?.focus(), 30); } }, [open]);
  useEffect(() => setI(0), [q]);
  const usable = (c: Company) => c.synthetic || liveAvailable;
  const choose = (c?: Company) => { if (c && usable(c)) { onPick(c.ticker); onClose(); } };

  if (!open) return null;
  return (
    <div className="palette-root">
      <div className="sheet-backdrop" onClick={onClose} aria-hidden="true" />
      <div className="palette" role="dialog" aria-modal="true" aria-label="Choose a company"
        onKeyDown={(e) => {
          if (e.key === "Escape") onClose();
          if (e.key === "ArrowDown") { e.preventDefault(); setI((x) => Math.min(list.length - 1, x + 1)); }
          if (e.key === "ArrowUp") { e.preventDefault(); setI((x) => Math.max(0, x - 1)); }
          if (e.key === "Enter") { e.preventDefault(); choose(list[i]); }
        }}>
        <div className="palette-search">
          <Icon name="search" />
          <input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search companies"
            aria-label="Search companies" role="combobox" aria-expanded="true" aria-controls="palette-list"
            aria-activedescendant={list[i] ? `pal-${list[i].ticker}` : undefined} />
          <kbd>esc</kbd>
        </div>
        <ul id="palette-list" role="listbox" className="palette-list">
          {list.map((c, k) => (
            <li key={c.ticker} id={`pal-${c.ticker}`} role="option" aria-selected={k === i} aria-disabled={!usable(c)}
              className={`${k === i ? "active" : ""}${usable(c) ? "" : " disabled"}`}
              onMouseEnter={() => setI(k)} onClick={() => choose(c)}>
              <span className="pal-ticker">{c.ticker}</span>
              <span className="pal-name">{c.synthetic ? "Fernwood Provisions Co." : c.name}</span>
              <span className="pal-sector">{c.synthetic ? "Synthetic demo" : c.sector}</span>
            </li>
          ))}
          {list.length === 0 && <li className="palette-empty">No supported company matches “{q}”. Banks, insurers and foreign filers aren't supported.</li>}
        </ul>
        {!liveAvailable && <p className="palette-note">Live SEC data is off: add <code>SEC_USER_AGENT</code> to <code>.env</code>. The synthetic demo works offline.</p>}
      </div>
    </div>
  );
}

export function SettingsSheet({ open, onClose, meta, settings, onChange }: {
  open: boolean; onClose: () => void; meta: Meta; settings: Settings; onChange: (s: Settings) => void;
}) {
  const steps: Record<string, number> = { revenue_decline_pct: 0.5, margin_drop_pp: 0.5, current_ratio_min: 0.1, leverage_increase_pp: 0.5, cash_conversion_min: 0.1 };
  return (
    <Sheet open={open} onClose={onClose} title="Analysis settings">
      <div className="settings">
        <div className="setting">
          <div className="setting-label">Fiscal years</div>
          <Segmented label="Fiscal years" value={settings.years} onChange={(years) => onChange({ ...settings, years })}
            options={[3, 4, 5].map((y) => ({ value: y, label: `${y} years` }))} />
          <p className="fine">Most recent original 10-K filings, subject to availability.</p>
        </div>
        <div className="setting">
          <div className="setting-label">Screening thresholds</div>
          {meta.rules.filter((r) => r.threshold_key).map((r) => (
            <label key={r.rule_id} className="field">
              <span>{r.threshold_label}</span>
              <input type="number" min={0} step={steps[r.threshold_key!] ?? 0.1} value={settings.thresholds[r.threshold_key!]}
                onChange={(e) => {
                  const v = parseFloat(e.target.value);
                  if (!Number.isNaN(v) && v >= 0) onChange({ ...settings, thresholds: { ...settings.thresholds, [r.threshold_key!]: v } });
                }} />
            </label>
          ))}
          <p className="fine">Generic screening cutoffs. Industry and business model change what is normal.</p>
          <button type="button" className="btn" onClick={() => onChange({ years: 5, thresholds: { ...meta.default_thresholds } })}>Reset to defaults</button>
        </div>
      </div>
    </Sheet>
  );
}
