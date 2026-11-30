# Company Risk Analyst

**What changed in a company's financial condition, which numerical signals deserve investigation, and what evidence
supports that conclusion?**

A research workspace for annual 10-K data from the SEC. A deterministic Python engine selects each fact by its actual
fiscal dates, computes nine liquidity, leverage, profitability and cash metrics, and runs eight transparent screening
rules. A React interface lets you trace **every number** to its XBRL tag, fiscal period, filing accession and a
calculation you can rerun, and compare fifteen companies on one methodology.

![Overview](docs/design/overview-light.jpg)

It is a junior analyst's workstation, not a rating tool. It does not issue credit ratings, predict bankruptcy, or make
investment recommendations.

## Highlights

- **Show the evidence.** Select any number to open a sheet with its formula, numerator and denominator (tags,
  periods, accessions), derivations, caveats, SEC links, and a Python snippet that reproduces it.
- **Fifteen companies, one methodology.** Apple, Microsoft, Alphabet, Meta, NVIDIA, Amazon, Walmart, Costco, Home
  Depot, Coca-Cola, PepsiCo, P&G, Nike, McDonald's, Johnson & Johnson. Every CIK is verified against the SEC's ticker
  file, and every company passes an automated admission gate. Plus an offline demo for a clearly fictional company.
- **Peer comparison.** Rank any metric across companies with each one's own fiscal year end shown, filter by sector,
  sort, and click through to the evidence.
- **Defensible data handling.** Periods are chosen by date, never by the API's `fy` label, and 52/53-week years are
  handled. Each ratio uses one filing. Conflicting facts are withheld, missing values stay missing, and restatements,
  amendments and tag changes are disclosed.
- **Total liabilities, free cash flow and debt, honestly.** Total liabilities are derived from the balance-sheet
  identity when untagged (Walmart, Coca-Cola, Nike). Debt avoids double counting across overlapping tags and excludes
  leases. Every assumption is shown in the evidence.
- **Validated by hand.** 10 company-years checked line by line against the filed statements, with zero differences
  ([docs/VALIDATION.md](docs/VALIDATION.md)).
- **Optional AI commentary, after verification.** Claude explains computed results; every citation is checked in code.

## Run it (Windows PowerShell)

Requires Python 3.12. The built frontend is committed, so Node is only needed if you change the UI.

```powershell
py -3.12 -m venv .venv
```
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
```powershell
.\.venv\Scripts\python.exe -m api
```

Open http://localhost:8000. Without any configuration you get the offline demo company. macOS/Linux: use
`python3.12 -m venv .venv` and `.venv/bin/python`.

### Live SEC data

The SEC asks automated tools to identify themselves. Copy `.env.example` to `.env` and set your own details:

```
SEC_USER_AGENT=Your Name your.email@example.com
```

The API sends it only to `sec.gov` / `data.sec.gov`, paces itself to at most 4 requests per second, caches responses
for 24 hours in `data/cache/`, retries 429/5xx a bounded number of times, and never retries a 403. The first Compare
load fetches fifteen companies (about 20 seconds); after that it's cached.

### Optional AI commentary

Put `ANTHROPIC_API_KEY` in `.env` to enable **Generate commentary** in the Memo view (default model
`claude-opus-5-5`, override with `ANTHROPIC_MODEL`). API usage is billed per token through the Claude Console and is
separate from a Claude.ai subscription. The key stays on the server and never appears in any response or export
(tested). Generation happens only on a click and is cached per analysis.

## Develop

```powershell
.\.venv\Scripts\python.exe -m api --reload
```
```powershell
cd web; npm install; npm run dev
```

The Vite dev server runs on http://localhost:5173 and proxies `/api` to the Python API. `npm run build` type-checks
and rebuilds `web/dist`.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```
```powershell
.\.venv\Scripts\python.exe -m pytest -m live
```
```powershell
cd web; npm test
```

The offline suite uses local fixtures and mocked HTTP. The live suite hits the real SEC API and is kept separate so
network problems never look like code defects. CI runs the offline suites and the frontend type-check and build.

## Architecture

```mermaid
flowchart LR
    SEC[(SEC EDGAR<br/>companyfacts + submissions)] -->|declared UA, cache,<br/>pacing, bounded retries| CL[sec_client]
    DEMO[(Synthetic demo<br/>fictional company)] --> PL
    CL --> PL[pipeline]
    PL --> EX[extraction<br/>dates, tags, derivations]
    EX -->|facts with provenance| ME[metrics]
    ME --> RU[rules + coverage]
    RU --> MEMO[deterministic memo]
    RU --> API[FastAPI<br/>JSON + exports]
    MEMO --> API
    RU -.->|computed values + evidence ids| AI[Claude commentary]
    AI -.->|citations validated in code| API
    API --> WEB[React + TypeScript UI]
```

| Layer | Files | Responsibility |
|---|---|---|
| Engine | `cra/` | All financial logic. No web framework, no LLM in the calculation path |
| API | `api/main.py` | Serializes engine results; peers, exports, AI; serves `web/dist` |
| UI | `web/src/` | React + TypeScript, hand-drawn SVG charts, no UI library |
| Demo data | `scripts/build_demo_data.py` | Reproducible synthetic dataset |

## Metrics (methodology v1.1)

| Metric | Formula | Not computed when |
|---|---|---|
| Current ratio | Current assets / Current liabilities | Current liabilities ≤ 0 or an input is missing |
| Cash ratio | Cash and cash equivalents / Current liabilities | as above (excludes marketable securities) |
| Liabilities to assets | Total liabilities / Total assets | Assets ≤ 0 |
| Liabilities to equity | Total liabilities / Shareholders' equity | **Equity ≤ 0**: a negative ratio would look *less* leveraged as the deficit grows |
| Debt to equity | Total debt / Shareholders' equity | Equity ≤ 0, or no long-term debt fact |
| Net profit margin | Net income / Revenue | Revenue ≤ 0 |
| Operating cash flow margin | Operating cash flow / Revenue | Revenue ≤ 0 |
| Free cash flow margin | (Operating cash flow − Capex) / Revenue | Capex or OCF missing |
| Revenue growth | Revenue / prior-year revenue − 1, both from the **same** 10-K | Prior ≤ 0, or no adjacent comparative |

Screening rules: revenue decline, net margin compression, negative operating cash flow, negative free cash flow, low
current ratio, rising leverage, shareholders' deficit, weak cash conversion. All thresholds are editable. A check
that cannot run is a coverage gap, never a pass. There is no composite risk score.

The complete selection policy, tag mapping and rule list are in the app's **Methodology** page, generated from the
same constants the engine uses.

## Project status

| | Status (2026-11-30) |
|---|---|
| Offline Python tests | 93 passed (engine, hand-calculated fixture, SEC client failure modes, API contract) |
| Live SEC tests | 17 passed (CIK mapping, admission gate for all 15 companies, liabilities identity) |
| Frontend | Type-check and production build pass; 6 unit tests pass |
| Manual validation | 10 company-years hand-checked, zero differences ([worksheet](docs/VALIDATION.md)) |
| Visual check | 1440 px light and dark, 375 px mobile, in a real browser |
| AI commentary | Implemented and tested with a mocked client. **Not yet run against the live API** (no key configured) |

## Limitations

- Annual 10-K XBRL only. Risk factors, MD&A, covenants, litigation and footnotes are not read.
- Values are as originally reported. Amendments and later restatements are disclosed, not merged.
- Total debt is assembled from inconsistently used tags; companies with ambiguous splits carry a visible warning.
- Not point-in-time safe for backtesting. Generic thresholds; business models change what is normal.
- Large US non-financial filers only. Banks, insurers, captive-finance industrials and foreign filers need different
  frameworks.

## More

[docs/VALIDATION.md](docs/VALIDATION.md) · [docs/DESIGN.md](docs/DESIGN.md) · [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) ·
[docs/INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md) · [docs/RESUME_BULLETS.md](docs/RESUME_BULLETS.md) ·
[docs/ROADMAP.md](docs/ROADMAP.md) · [CLAUDE.md](CLAUDE.md)
