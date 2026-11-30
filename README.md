# Company Risk Analyst

**What changed in a company's financial condition, which numerical signals deserve investigation, and what evidence
supports that conclusion?**

Company Risk Analyst pulls annual 10-K data from the SEC's XBRL APIs, computes seven liquidity, leverage,
profitability, and cash-generation metrics with a deterministic engine, runs transparent screening rules, and lets you
trace **every number** back to its XBRL tag, fiscal dates, filing accession, and a calculation you can reproduce by
hand. An optional Claude feature explains the verified results. It never calculates them.

![Overview](docs/design/after-overview.jpg)

It is a junior analyst's research workstation, not a rating tool: it does not issue credit ratings, predict
bankruptcy, or make investment recommendations.

## What it does

- **Five supported companies**: Apple, Microsoft, Walmart, Coca-Cola, Nike (CIKs verified against the SEC's official
  ticker file). Plus an offline demo for a clearly labelled **fictional** company.
- **Defensible period selection**: picks annual facts by actual start/end dates (52/53-week aware), never by the API's
  `fy` field; every ratio uses facts from one 10-K; conflicts are withheld, not guessed; missing stays missing.
- **Show the evidence**: pick any metric and year to see the definition, formula, exact inputs with tags and
  accessions, selection notes, SEC links, and a Python snippet that reproduces the number.
- **Review flags without a fake score**: seven rules with editable thresholds. Unevaluable checks reduce coverage;
  they never count as passes.
- **Data-quality detection**: restatements in later filings, 10-K/A amendments, tag changes, conflicting facts, and
  a balance-sheet-identity cross-check.
- **Exports**: a zip bundle with `analysis.json` (incl. SHA-256 hashes of the exact SEC responses), CSVs, and the memo.

## Quick start (Windows PowerShell)

Requires Python 3.12 (`py -0` lists installed versions). From the project folder:

```powershell
py -3.12 -m venv .venv
```
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The app opens at http://localhost:8501. Choose **Offline demo (fictional company)** in the sidebar: no network or
keys needed. macOS/Linux: use `python3.12 -m venv .venv` and `.venv/bin/python` instead.

## Live SEC access

The SEC asks automated clients to identify themselves. Copy `.env.example` to `.env` and set your own name and email:

```
SEC_USER_AGENT=Your Name your.email@example.com
```

`.env` is gitignored. The client sends that header only to `sec.gov` / `data.sec.gov`, paces itself to at most 4
requests per second (SEC fair-access limit is 10), caches responses for 24 hours in `data/cache/`, retries 429/5xx a
bounded number of times, and never retries a 403. Then pick **Live SEC data** in the sidebar.

## Optional AI commentary

Put `ANTHROPIC_API_KEY` in `.env` to enable a **Generate AI commentary** button in the Memo tab. Default model:
`claude-opus-5-5` (override with `ANTHROPIC_MODEL`; check current model IDs in Anthropic's documentation).

- **API access is separate from a Claude.ai subscription.** A chat subscription does not include API credits; API
  calls are billed per token through the Claude Console.
- The key is read server-side by the official `anthropic` SDK. It never reaches the browser, the payload, logs, or
  exports (tested).
- Claude receives only computed metrics, facts, rule results, and coverage notes, each with an evidence id. It must
  separate observations, interpretations, and open questions. The app checks every cited id, flags unknown ids,
  strips model-written URLs, and builds links itself. Each statement gets a manual review control.
- Generation happens only on a button click and is cached per payload, so reruns do not re-bill.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```
```powershell
.\.venv\Scripts\python.exe -m pytest -m live
```

The first command runs the offline suite (local fixtures, mocked network). The second hits the real SEC API and is
kept separate so network problems never look like code defects. Current results are in
[Project status](#project-status).

## Command line

```powershell
.\.venv\Scripts\python.exe -m cra demo --memo
```
```powershell
.\.venv\Scripts\python.exe -m cra analyze WMT --facts --out exports/WMT_bundle.zip
```

## Architecture

```mermaid
flowchart LR
    SEC[(SEC EDGAR<br/>companyfacts + submissions)] -->|declared UA, cache,<br/>pacing, retries| CL[sec_client]
    DEMO[(Synthetic demo JSON<br/>fictional company)] --> PL
    CL --> PL[pipeline]
    PL --> EX[extraction<br/>period + tag policy]
    EX -->|Facts with provenance| ME[metrics]
    ME --> RU[rules + coverage]
    RU --> MEMO[deterministic memo]
    RU --> EXP[export bundle<br/>JSON / CSV / hashes]
    RU -.->|computed results + evidence ids only| AI[ai: Claude commentary]
    AI -.->|every cited id validated in code| UI
    MEMO --> UI[Streamlit app]
    EXP --> UI
```

Everything in `cra/` is plain Python with no Streamlit or LLM imports in the calculation path, so it is testable
in isolation. `app.py` only renders.

| Module | Responsibility |
|---|---|
| `cra/sec_client.py` | HTTP with User-Agent, disk cache with retrieval time and SHA-256, pacing, timeouts, bounded retries |
| `cra/extraction.py` | `SELECTION_POLICY`, tag mapping, annual-period selection, derivation, data-quality checks |
| `cra/metrics.py` | Metric definitions and calculation; unavailable / not-meaningful handling |
| `cra/rules.py` | Screening rules, thresholds, coverage |
| `cra/memo.py`, `cra/export.py` | Deterministic memo; CSV/JSON/zip bundle |
| `cra/ai.py` | Bounded payload, structured output, citation validation, cache |
| `scripts/build_demo_data.py` | Reproducible synthetic dataset |
| `ui/` + `.streamlit/config.toml` | Presentation only: design tokens, scoped CSS, components, views ([docs/DESIGN.md](docs/DESIGN.md)) |

## Metrics

| Metric | Formula | Not computed when |
|---|---|---|
| Current ratio | Current assets / Current liabilities | Current liabilities ≤ 0 or an input is missing |
| Cash ratio | Cash and cash equivalents / Current liabilities | as above (excludes marketable securities) |
| Liabilities to assets | Total liabilities / Total assets | Assets ≤ 0 |
| Liabilities to equity | Total liabilities / Shareholders' equity | **Equity ≤ 0**: a negative ratio would look *less* leveraged as the deficit grows |
| Net profit margin | Net income / Revenue | Revenue ≤ 0 |
| Operating cash flow margin | Operating cash flow / Revenue | Revenue ≤ 0 |
| Revenue growth | Revenue / Prior-year revenue - 1, both from the **same** 10-K | Prior ≤ 0, or no adjacent annual comparative |

Total liabilities are **not** interest-bearing debt. When a company does not tag a total (Walmart, Coca-Cola, Nike),
it is derived from the same filing: total liabilities and equity - total equity incl. noncontrolling interests -
temporary equity, labelled as derived, with components cited. Debt/EBITDA, interest coverage, quick ratio, free
cash flow, and composite scores are deliberately deferred.

The full selection policy and rule list are in the app's **Methodology** tab, generated from the same constants the
code uses.

## Project status

| | Status |
|---|---|
| Offline test suite | 80 passed, including 8 headless UI tests that render every view (run 2026-11-30) |
| Live SEC tests | 7 passed (run 2026-11-30) |
| Mutation check | Breaking the 53-week window, conflict handling, or missing-value handling makes 3-31 tests fail |
| Manual validation | 4 company-years checked against filed statements: 40/40 inputs and 28/28 ratios match ([worksheet](docs/VALIDATION.md)). MSFT, KO, NKE pending |
| AI commentary | Implemented and unit-tested with a mocked client. **Not yet run against the live API** (no key configured) |

## Limitations

- Annual 10-K XBRL only. Risk factors, MD&A, covenants, litigation, and footnotes are not read.
- Values are as originally reported. Amendments and later restatements are detected and disclosed, not merged.
- Not point-in-time safe for backtesting (availability-by-date is not enforced or tested).
- Generic thresholds; industry and business model change what is normal.
- Five non-financial US filers. Banks, insurers, and foreign filers need different frameworks.

## More

- [docs/VALIDATION.md](docs/VALIDATION.md): manual validation worksheet
- [docs/DESIGN.md](docs/DESIGN.md): design system, before/after screenshots
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md): two-minute demo
- [docs/INTERVIEW_GUIDE.md](docs/INTERVIEW_GUIDE.md): how to defend the design
- [docs/RESUME_BULLETS.md](docs/RESUME_BULLETS.md): honest resume drafts
- [docs/ROADMAP.md](docs/ROADMAP.md): done, verified, blocked, deferred
- [CLAUDE.md](CLAUDE.md) and `.claude/skills/`: how this repo is worked on with Claude Code
