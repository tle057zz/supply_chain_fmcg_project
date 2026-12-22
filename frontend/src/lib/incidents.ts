import "server-only";

import { ApiError, apiGet } from "@/lib/api";

export type IncidentHypothesis = {
  label: "hypothesis";
  statement: string;
};

export type IncidentEvidence = {
  source: string;
  metric: string;
  scope: string;
  baseline_rate: string;
  observed_rate: string;
  baseline_outcome_count: number;
  observed_outcome_count: number;
  baseline_late_count: number;
  observed_late_count: number;
  batch_id: string;
  threshold_rule: string;
  min_sample_size: number;
};

export type IncidentReport = {
  report_kind: "template";
  alert_id: number;
  snapshot_at: string;
  run_id: number;
  detected_at: string;
  severity: string;
  title: string;
  summary: string;
  evidence: IncidentEvidence;
  hypotheses: IncidentHypothesis[];
  assumptions: string[];
};

export function fetchIncident(alertId: number): Promise<IncidentReport> {
  return apiGet<IncidentReport>(`/api/v1/alerts/${alertId}`);
}

export function incidentErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.detail) {
    return error.detail;
  }
  if (error instanceof ApiError && error.status === 404) {
    return "Alert not found.";
  }
  if (error instanceof ApiError && error.status === 503) {
    return "Warehouse is unavailable.";
  }
  return "The incident report is unavailable.";
}
