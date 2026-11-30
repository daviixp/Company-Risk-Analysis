import { useCallback, useEffect, useMemo, useState } from "react";
import { api, download, query } from "./api";
import { CompanyPalette, SettingsSheet } from "./chrome";
import { ErrorState, Icon, Pill, Sheet, Skeleton } from "./components";
import { EvidenceContent } from "./evidence";
import { date, dateTime, fye } from "./format";
import { href, parseHash, useHash, useResource, useStored, VIEWS, type View } from "./hooks";
import type { Analysis, Company, Meta, Settings } from "./types";
import { Compare } from "./views/Compare";
import { Evidence } from "./views/Evidence";
import { Flags } from "./views/Flags";
import { Memo } from "./views/Memo";
import { Methodology } from "./views/Methodology";
import { Overview } from "./views/Overview";
import { Trends } from "./views/Trends";
import { WorkspaceContext } from "./workspace";

export function App() {
  const meta = useResource("meta", () => api.meta());
  const companies = useResource("companies", () => api.companies());
  if (meta.error || companies.error) {
    return <div className="boot"><ErrorState error={(meta.error ?? companies.error)!} onRetry={() => { meta.reload(); companies.reload(); }} /></div>;
  }
  if (!meta.data || !companies.data) return <div className="boot"><div className="spinner" aria-label="Loading" /></div>;
  return <Shell meta={meta.data} companies={companies.data} />;
}

function Shell({ meta, companies }: { meta: Meta; companies: Company[] }) {
  const hash = useHash();
  const fallback = meta.live_available ? "AAPL" : "DEMO";
  const route = parseHash(hash.split("?")[0], fallback);
  const [stored, setStored] = useStored<Settings>("cra-settings-v1", { years: 5, thresholds: {} });
  const settings = useMemo<Settings>(() => ({ years: stored.years, thresholds: { ...meta.default_thresholds, ...stored.thresholds } }), [stored, meta]);
  const [palette, setPalette] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const current = route.page === "company" ? route.ticker : undefined;

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette(true); }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);
  useEffect(() => { window.scrollTo({ top: 0 }); }, [route.page, current]);

  const company = companies.find((c) => c.ticker === current);
  const lastCompany = current ?? fallback;

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <nav className="topbar" aria-label="Primary">
        <div className="topbar-inner">
          <a className="brand" href={href({ page: "company", ticker: lastCompany, view: "overview" })} aria-label="Risk Analyst home">
            <span className="brand-mark" aria-hidden="true" />Risk Analyst
          </a>
          <button type="button" className="company-switch" onClick={() => setPalette(true)} aria-label="Switch company (Control or Command K)">
            <span>{company ? (company.synthetic ? "Demo company" : company.name) : "Companies"}</span>
            <Icon name="down" size={14} />
            <kbd className="hide-sm">⌘K</kbd>
          </button>
          <div className="topbar-links">
            <a href="#/compare" aria-current={route.page === "compare" ? "page" : undefined}>Compare</a>
            <a href="#/methodology" aria-current={route.page === "methodology" ? "page" : undefined}>Methodology</a>
            <button type="button" className="icon-btn" onClick={() => setSettingsOpen(true)} aria-label="Analysis settings">
              <Icon name="sliders" />
            </button>
          </div>
        </div>
      </nav>

      <div id="main" tabIndex={-1}>
        {route.page === "company" && (company
          ? <CompanyWorkspace key={company.ticker} company={company} view={route.view} meta={meta} settings={settings} hash={hash} />
          : <main className="page"><ErrorState error={{ kind: "unsupported", message: `${route.ticker} is not a supported company.`, status: 404, name: "ApiError" }}
              action={<a className="btn" href={href({ page: "company", ticker: fallback, view: "overview" })}>Go to {fallback}</a>} /></main>)}
        {route.page === "compare" && <Compare meta={meta} settings={settings} current={lastCompany} />}
        {route.page === "methodology" && <Methodology meta={meta} />}
      </div>

      <footer className="footer">
        <div>Methodology v{meta.methodology_version} · Data: SEC EDGAR XBRL · A research aid, not investment advice, a credit rating or a bankruptcy prediction.</div>
      </footer>

      <CompanyPalette open={palette} onClose={() => setPalette(false)} companies={companies} liveAvailable={meta.live_available}
        onPick={(t) => { window.location.hash = href({ page: "company", ticker: t, view: route.page === "company" ? route.view : "overview" }); }} />
      <SettingsSheet open={settingsOpen} onClose={() => setSettingsOpen(false)} meta={meta} settings={settings}
        onChange={(s) => setStored({ years: s.years, thresholds: s.thresholds })} />
    </>
  );
}

function CompanyWorkspace({ company, view, meta, settings, hash }: {
  company: Company; view: View; meta: Meta; settings: Settings; hash: string;
}) {
  const qs = query(settings, meta.default_thresholds);
  const res = useResource(`analysis/${company.ticker}?${qs}`, (signal) => api.analysis(company.ticker, qs, signal));
  const [evidence, setEvidence] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const openEvidence = useCallback((id: string) => setEvidence(id), []);

  // Deep link from Compare: #/company/AAPL/overview?ev=M:fcf_margin:2026-09-26
  useEffect(() => {
    const ev = new URLSearchParams(hash.split("?")[1] ?? "").get("ev");
    if (ev && res.data) {
      setEvidence(ev);
      history.replaceState(null, "", hash.split("?")[0]);
    }
  }, [hash, res.data]);

  if (res.error) {
    return (
      <main className="page">
        <Hero company={company} />
        <ErrorState error={res.error} onRetry={res.reload}
          action={!company.synthetic && <a className="btn" href={href({ page: "company", ticker: "DEMO", view: "overview" })}>Open the offline demo</a>} />
      </main>
    );
  }
  const a = res.data;
  return (
    <WorkspaceContext.Provider value={a ? { meta, analysis: a, settings, openEvidence } : null}>
      <main className="page">
        <Hero company={company} analysis={a} />
        <div className="subnav" role="navigation" aria-label={`${company.ticker} sections`}>
          <div className="subnav-inner">
            <span className="subnav-name">{company.synthetic ? "Fernwood (demo)" : company.ticker}</span>
            <div className="subnav-links">
              {VIEWS.map((v) => (
                <a key={v.id} href={href({ page: "company", ticker: company.ticker, view: v.id })}
                  aria-current={view === v.id ? "page" : undefined}>{v.label}</a>
              ))}
            </div>
            <button type="button" className="btn btn-primary btn-sm" disabled={!a || exporting}
              onClick={async () => {
                setExporting(true);
                try { await download(`/api/export/${company.ticker}`, `${company.ticker}_analysis_bundle.zip`, { years: settings.years, thresholds: settings.thresholds }); }
                finally { setExporting(false); }
              }}>
              {exporting ? "Exporting…" : "Export"}
            </button>
          </div>
        </div>
        {!a ? <LoadingWorkspace live={!company.synthetic} /> : (
          <div className="fade-in" key={view}>
            {view === "overview" && <Overview />}
            {view === "trends" && <Trends />}
            {view === "flags" && <Flags />}
            {view === "evidence" && <Evidence />}
            {view === "memo" && <Memo />}
          </div>
        )}
      </main>
      {a && (
        <Sheet open={evidence !== null} onClose={() => setEvidence(null)} title="Show the evidence" wide>
          {evidence && <EvidenceContent id={evidence} />}
        </Sheet>
      )}
    </WorkspaceContext.Provider>
  );
}

function Hero({ company, analysis: a }: { company: Company; analysis?: Analysis | null }) {
  const latest = a?.filings[a.filings.length - 1];
  return (
    <header className="hero">
      <div className="eyebrow">{company.synthetic ? "Synthetic demo" : company.sector}{company.cik ? ` · CIK ${company.cik}` : ""} · {company.fiscal_year_note}</div>
      <h1 className="display">{company.synthetic ? "Fernwood Provisions Co." : company.name}</h1>
      <div className="hero-meta">
        {company.synthetic ? <Pill kind="synthetic">Fictional company · invented numbers</Pill> : <Pill kind="live">Live SEC data</Pill>}
        {a ? (
          <>
            <span>Fiscal years <b>{fye(a.periods[0]).replace("FYE ", "")}</b> – <b>{fye(a.periods[a.periods.length - 1]).replace("FYE ", "")}</b></span>
            {latest && <span>Latest 10-K filed <b>{date(latest.filed)}</b></span>}
            <span>{company.synthetic ? "Generated" : "Retrieved"} {dateTime(a.source.retrieved_at)}</span>
          </>
        ) : <span className="muted">Loading filings…</span>}
      </div>
      {company.synthetic && (
        <p className="synthetic-note">Fernwood Provisions Co. does not exist. Its data was built to exercise every selection rule: a 53-week year, a conflicting fact, a restatement, an amendment, missing tags and derived values. It never links to the SEC.</p>
      )}
    </header>
  );
}

function LoadingWorkspace({ live }: { live: boolean }) {
  return (
    <div className="view" aria-busy="true">
      <p className="muted" role="status">{live ? "Loading 10-K data from SEC EDGAR…" : "Loading the synthetic demo…"}</p>
      <Skeleton lines={2} height={22} />
      <div className="kpis skeleton-kpis">{Array.from({ length: 6 }, (_, i) => <div key={i} className="kpi"><Skeleton lines={3} /></div>)}</div>
      <div className="panel"><Skeleton lines={6} /></div>
    </div>
  );
}
