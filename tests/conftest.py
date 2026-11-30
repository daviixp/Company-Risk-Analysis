"""Tiny builders for companyfacts-shaped fixtures, so each test states exactly the XBRL rows it needs."""

from __future__ import annotations

import pytest

from cra.companies import Company

FIXTURE_CO = Company("TEST", "Fixture Co (test only)", None, "test fixture", synthetic=True)
REAL_CIK_CO = Company("REAL", "Real-CIK Co (test only)", 123456, "test fixture")


class CF:
    """Accumulates XBRL rows and submissions rows. All values are plain integers in USD."""

    def __init__(self):
        self.gaap: dict = {}
        self.rows: list[dict] = []

    def add(self, tag, val, accn, end, start=None, form="10-K", filed="2025-03-01", fy=None, fp="FY", unit="USD"):
        row = {"end": end, "val": val, "accn": accn, "form": form, "filed": filed, "fy": fy, "fp": fp}
        if start:
            row["start"] = start
        self.gaap.setdefault(tag, {"units": {}})["units"].setdefault(unit, []).append(row)
        return self

    def filing(self, accn, filed, report, form="10-K", doc="doc.htm"):
        self.rows.append({"accessionNumber": accn, "form": form, "filingDate": filed, "reportDate": report,
                          "primaryDocument": doc})
        return self

    def annual(self, accn, start, end, filed, *, revenue=1000, ni=100, ocf=120, assets=2000, ca=800, cl=500,
               cash=200, liab=1200, eq=800, register=True, rev_tag="Revenues", prior=None):
        """One complete 10-K. prior=(prior_start, prior_end, prior_revenue) adds a revenue comparative."""
        for tag, v in (("NetIncomeLoss", ni), ("NetCashProvidedByUsedInOperatingActivities", ocf), (rev_tag, revenue)):
            if v is not None:
                self.add(tag, v, accn, end, start, filed=filed)
        if prior:
            self.add(rev_tag, prior[2], accn, prior[1], prior[0], filed=filed)
        for tag, v in (("Assets", assets), ("LiabilitiesAndStockholdersEquity", assets), ("AssetsCurrent", ca),
                       ("LiabilitiesCurrent", cl), ("CashAndCashEquivalentsAtCarryingValue", cash),
                       ("Liabilities", liab), ("StockholdersEquity", eq)):
            if v is not None:
                self.add(tag, v, accn, end, filed=filed)
        if register:
            self.filing(accn, filed, end)
        return self

    @property
    def facts(self) -> dict:
        return {"cik": 0, "facts": {"us-gaap": self.gaap}}


@pytest.fixture
def cf() -> CF:
    return CF()
