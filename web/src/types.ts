// Shapes returned by api/main.py. Keep in sync with `serialize()` and the endpoint functions there.

export interface Company {
  ticker: string;
  name: string;
  cik: number | null;
  sector: string;
  fiscal_year_note: string;
  synthetic: boolean;
}

export interface Fact {
  fact_id: string;
  line_item: string;
  label: string;
  taxonomy: string;
  tag: string;
  unit: string;
  value: number | null;
  period_start: string | null;
  period_end: string;
  form: string;
  filed: string | null;
  accession: string;
  api_fy: number | null;
  api_fp: string | null;
  filing_url: string | null;
  concept_url: string | null;
  status: "ok" | "missing" | "conflict";
  notes: string[];
  derived_from: string[];
  formula: string | null;
}

export type MetricStatus = "ok" | "unavailable" | "not_meaningful";

export interface Metric {
  id: string;
  metric_id: string;
  period_end: string;
  value: number | null;
  status: MetricStatus;
  reason: string | null;
  calculation: string | null;
  notes: string[];
  inputs: { role: string; fact_id: string }[];
}

export type RuleStatus = "triggered" | "not_triggered" | "not_evaluable";

export interface RuleResult {
  id: string;
  rule_id: string;
  period_end: string;
  status: RuleStatus;
  observed: number | null;
  threshold: number | null;
  detail: string;
  evidence_ids: string[];
}

export interface Issue {
  severity: "info" | "warning";
  category: string;
  message: string;
  period_end: string | null;
  line_item: string | null;
}

export interface Filing {
  accession: string;
  form: string;
  filed: string;
  period_end: string;
  period_end_source: string;
  primary_document: string | null;
  verified: boolean;
  index_url: string | null;
  document_url: string | null;
  viewer_url: string | null;
}

export interface Coverage {
  metrics_total: number;
  metrics_computed: number;
  metrics_unavailable: number;
  metrics_not_meaningful: number;
  rules_total: number;
  rules_evaluated: number;
  rules_not_evaluable: number;
  rules_triggered: number;
}

export interface Analysis {
  company: Company;
  methodology_version: string;
  source: {
    type: "sec_live" | "synthetic_demo";
    description: string;
    retrieved_at: string;
    documents: { label: string; url: string | null; retrieved_at: string; sha256: string; from_cache: boolean }[];
  };
  periods: string[];
  filings: Filing[];
  facts: Record<string, Fact>;
  metrics: Metric[];
  rules: RuleResult[];
  issues: Issue[];
  coverage: Coverage;
  thresholds: Record<string, number>;
  memo_markdown: string;
}

export interface MetricDef {
  metric_id: string;
  name: string;
  category: string;
  formula: string;
  unit: "x" | "%";
  numerator: string;
  denominator: string;
  definition: string;
  interpretation: string;
  limitations: string;
  nonpositive_denominator: string;
}

export interface RuleDef {
  rule_id: string;
  name: string;
  trigger: string;
  threshold_key: string | null;
  default: number | null;
  threshold_label: string | null;
  why: string;
  caveat: string;
  question: string;
}

export interface LineItemDef {
  key: string;
  label: string;
  kind: string;
  tags: string[];
  definition: string;
  core: boolean;
}

export interface Meta {
  methodology_version: string;
  live_available: boolean;
  ai_available: boolean;
  ai_model: string;
  metrics: MetricDef[];
  rules: RuleDef[];
  line_items: LineItemDef[];
  selection_policy: { title: string; text: string }[];
  limitations: string[];
  default_thresholds: Record<string, number>;
}

export interface PeerRow {
  company: Company;
  error?: { kind: string; message: string } | string;
  period_end?: string;
  filing?: Filing;
  metrics?: Record<string, { id: string; value: number | null; status: MetricStatus; reason: string | null }>;
  series?: Record<string, { period_end: string; value: number | null }[]>;
  revenue?: number | null;
  flags?: { rule_id: string; detail: string }[];
  coverage?: Coverage;
  warnings?: number;
  retrieved_at?: string;
}

export interface Peers {
  methodology_version: string;
  years: number;
  rows: PeerRow[];
}

export interface Statement {
  text: string;
  fiscal_period_end?: string | null;
  evidence_ids: string[];
  unknown_ids: string[];
  citation_check: "passed" | "failed";
  problems: string[];
  review: string;
}

export interface Commentary {
  cache_key: string;
  model: string;
  prompt_version: string;
  generated_at: string;
  company: string;
  latest_fiscal_period_end: string;
  label: string;
  from_cache: boolean;
  sections: { observations: Statement[]; interpretations: Statement[]; open_questions: Statement[] };
}

export interface Settings {
  years: number;
  thresholds: Record<string, number>;
}
