"""Supported companies and SEC link builders.

CIKs were verified against the SEC's official mapping (https://www.sec.gov/files/company_tickers.json)
on 2026-11-30; `verify_ciks` re-checks them and `tests/live/` runs it against the live file.
Banks, insurers, and foreign filers are deliberately excluded: their statements need different metrics.
"""

from __future__ import annotations

from dataclasses import dataclass

SEC_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"


@dataclass(frozen=True)
class Company:
    ticker: str
    name: str
    cik: int | None  # None for the synthetic demo company
    fiscal_year_note: str
    synthetic: bool = False
    sector: str = ""

    @property
    def cik10(self) -> str:
        return f"{self.cik:010d}" if self.cik is not None else ""


TECH, RETAIL, STAPLES, CONSUMER, HEALTH = ("Technology", "Retail", "Consumer staples", "Consumer brands", "Health care")

# Large US non-financial filers. Added only after passing the automated checks in tests/live (5 verified annual
# filings, every core input present, no conflicts). Captive-finance industrials (e.g. Caterpillar), banks and
# insurers are excluded: their balance sheets need a different framework.
SUPPORTED: dict[str, Company] = {c.ticker: c for c in [
    Company("AAPL", "Apple Inc.", 320193, "52/53-week year ending the last Saturday of September", sector=TECH),
    Company("MSFT", "Microsoft Corporation", 789019, "Fiscal year ends June 30", sector=TECH),
    Company("GOOGL", "Alphabet Inc.", 1652044, "Fiscal year ends December 31", sector=TECH),
    Company("META", "Meta Platforms, Inc.", 1326801, "Fiscal year ends December 31", sector=TECH),
    Company("NVDA", "NVIDIA Corporation", 1045810, "52/53-week year ending the last Sunday of January", sector=TECH),
    Company("AMZN", "Amazon.com, Inc.", 1018724, "Fiscal year ends December 31", sector=RETAIL),
    Company("WMT", "Walmart Inc.", 104169, "Fiscal year ends January 31", sector=RETAIL),
    Company("COST", "Costco Wholesale Corporation", 909832, "52/53-week year ending the Sunday nearest August 31", sector=RETAIL),
    Company("HD", "The Home Depot, Inc.", 354950, "52/53-week year ending the Sunday nearest January 31", sector=RETAIL),
    Company("KO", "The Coca-Cola Company", 21344, "Fiscal year ends December 31", sector=STAPLES),
    Company("PEP", "PepsiCo, Inc.", 77476, "52/53-week year ending the last Saturday of December", sector=STAPLES),
    Company("PG", "The Procter & Gamble Company", 80424, "Fiscal year ends June 30", sector=STAPLES),
    Company("NKE", "NIKE, Inc.", 320187, "Fiscal year ends May 31", sector=CONSUMER),
    Company("MCD", "McDonald's Corporation", 63908, "Fiscal year ends December 31", sector=CONSUMER),
    Company("JNJ", "Johnson & Johnson", 200406, "52/53-week year ending the Sunday nearest December 31", sector=HEALTH),
]}

DEMO_COMPANY = Company(
    "DEMO",
    "Fernwood Provisions Co. (fictional, synthetic data)",
    None,
    "52/53-week year ending the Saturday nearest January 31 (synthetic)",
    synthetic=True,
    sector="Synthetic demo",
)


def verify_ciks(sec_tickers_json: dict) -> list[str]:
    """Compare SUPPORTED against the SEC ticker file. Returns a list of problems (empty = all verified)."""
    by_ticker = {row["ticker"]: row for row in sec_tickers_json.values()}
    problems = []
    for t, c in SUPPORTED.items():
        row = by_ticker.get(t)
        if row is None:
            problems.append(f"{t}: not found in SEC ticker file")
        elif int(row["cik_str"]) != c.cik:
            problems.append(f"{t}: configured CIK {c.cik} but SEC lists {row['cik_str']}")
    return problems


# --- SEC URL builders. Never called for synthetic companies, so the demo can't produce fake SEC links. ---

def filing_index_url(cik: int, accession: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{accession}-index.htm"


def primary_document_url(cik: int, accession: str, primary_document: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{primary_document}"


def inline_viewer_url(cik: int, accession: str, primary_document: str) -> str:
    return f"https://www.sec.gov/ix?doc=/Archives/edgar/data/{cik}/{accession.replace('-', '')}/{primary_document}"


def concept_api_url(cik: int, taxonomy: str, tag: str) -> str:
    return f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/{taxonomy}/{tag}.json"


def companyfacts_url(cik: int) -> str:
    return f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"


def submissions_url(cik: int) -> str:
    return f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
