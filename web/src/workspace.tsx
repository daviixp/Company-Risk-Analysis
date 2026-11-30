import { createContext, useContext } from "react";
import type { Analysis, Meta, MetricDef, RuleDef, Settings } from "./types";

export interface Workspace {
  meta: Meta;
  analysis: Analysis;
  settings: Settings;
  openEvidence: (id: string) => void;
}

export const WorkspaceContext = createContext<Workspace | null>(null);

export function useWorkspace(): Workspace {
  const ws = useContext(WorkspaceContext);
  if (!ws) throw new Error("useWorkspace outside a company workspace");
  return ws;
}

export function metricDef(meta: Meta, id: string): MetricDef {
  return meta.metrics.find((m) => m.metric_id === id)!;
}

export function ruleDef(meta: Meta, id: string): RuleDef {
  return meta.rules.find((r) => r.rule_id === id)!;
}

export function metricAt(a: Analysis, id: string, period: string | undefined) {
  return a.metrics.find((m) => m.metric_id === id && m.period_end === period);
}

export function factAt(a: Analysis, lineItem: string, period: string | undefined) {
  return period ? a.facts[`F:${lineItem}:${period}`] : undefined;
}

export function filingFor(a: Analysis, period: string) {
  return a.filings.find((f) => f.period_end === period);
}

export function triggerText(meta: Meta, ruleId: string, thresholds: Record<string, number>): string {
  const r = ruleDef(meta, ruleId);
  return r.trigger.replace("{t}", r.threshold_key ? String(thresholds[r.threshold_key]) : "");
}
