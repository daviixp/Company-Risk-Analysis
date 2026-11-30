"""Plain data records shared by every layer. No calculation logic lives here."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .companies import Company


@dataclass(frozen=True)
class Filing:
    """One original annual report (10-K) and the fiscal period it covers."""

    accession: str
    form: str
    filed: date
    period_end: date
    period_end_source: str  # how period_end was established (see extraction.annual_filings)
    primary_document: str | None
    verified: bool  # accession found in the SEC submissions index for this CIK
    index_url: str | None = None
    document_url: str | None = None
    viewer_url: str | None = None


@dataclass(frozen=True)
class Fact:
    """One selected input value with full provenance. value is None when status != 'ok' (never 0)."""

    fact_id: str
    line_item: str
    label: str
    taxonomy: str
    tag: str
    unit: str
    value: float | None
    period_start: date | None
    period_end: date
    form: str
    filed: date | None
    accession: str
    api_fy: int | None = None  # SEC 'fy' field: informational only, never used for selection
    api_fp: str | None = None
    filing_url: str | None = None
    concept_url: str | None = None
    status: str = "ok"  # ok | missing | conflict
    notes: tuple[str, ...] = ()
    derived_from: tuple[str, ...] = ()  # component fact ids (derived facts only)
    formula: str | None = None  # derivation formula (derived facts only)

    @property
    def ok(self) -> bool:
        return self.status == "ok" and self.value is not None

    @property
    def derived(self) -> bool:
        return bool(self.derived_from)


@dataclass(frozen=True)
class MetricResult:
    metric_id: str
    period_end: date
    value: float | None
    status: str  # ok | unavailable | not_meaningful
    reason: str | None = None
    inputs: tuple[tuple[str, Fact], ...] = ()  # (role, fact) e.g. ("Numerator: Current assets", fact)
    calculation: str | None = None
    notes: tuple[str, ...] = ()

    @property
    def evidence_id(self) -> str:
        return f"M:{self.metric_id}:{self.period_end.isoformat()}"

    @property
    def ok(self) -> bool:
        return self.status == "ok" and self.value is not None


@dataclass(frozen=True)
class RuleResult:
    rule_id: str
    period_end: date
    status: str  # triggered | not_triggered | not_evaluable
    observed: float | None
    threshold: float | None
    detail: str
    evidence_ids: tuple[str, ...] = ()

    @property
    def evidence_id(self) -> str:
        return f"R:{self.rule_id}:{self.period_end.isoformat()}"


@dataclass(frozen=True)
class DataIssue:
    severity: str  # info | warning
    category: str  # conflict | restatement | amendment | tag_change | period_mismatch | unverified_filing | duplicate_period | reconciliation
    message: str
    period_end: date | None = None
    line_item: str | None = None


@dataclass
class Analysis:
    company: Company
    source: str  # sec_live | synthetic_demo
    source_description: str
    retrieved_at: str
    periods: list[date]  # fiscal period ends in the window, ascending
    filings: dict[date, Filing]
    facts: dict[tuple[str, date], Fact]  # (line_item, filing period_end) -> fact
    metrics: list[MetricResult]
    rules: list[RuleResult]
    issues: list[DataIssue]
    thresholds: dict[str, float]
    documents: list[dict] = field(default_factory=list)  # raw source documents: url, retrieved_at, sha256
    methodology_version: str = ""

    def metric(self, metric_id: str, period_end: date) -> MetricResult | None:
        return next((m for m in self.metrics if m.metric_id == metric_id and m.period_end == period_end), None)

    def fact(self, line_item: str, period_end: date) -> Fact | None:
        return self.facts.get((line_item, period_end))

    def evidence_index(self) -> dict[str, object]:
        """Every citable identifier -> its record. The AI layer may cite only these keys."""
        idx: dict[str, object] = {f.fact_id: f for f in self.facts.values()}
        idx.update({m.evidence_id: m for m in self.metrics})
        idx.update({r.evidence_id: r for r in self.rules})
        return idx

    @property
    def latest(self) -> date | None:
        return self.periods[-1] if self.periods else None
