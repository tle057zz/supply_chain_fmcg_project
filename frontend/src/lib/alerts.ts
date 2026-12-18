import "server-only";

import { ApiError, apiGet } from "@/lib/api";

export type BusinessAlert = {
  alert_id: number;
  detected_at: string;
  metric: string;
  scope: string;
  baseline_rate: string;
  observed_rate: string;
  baseline_outcome_count: number;
  observed_outcome_count: number;
  baseline_late_count: number;
  observed_late_count: number;
  severity: string;
  batch_id: string;
  threshold_rule: string;
  min_sample_size: number;
};

export type BusinessAlertList = {
  snapshot_at: string;
  total: number;
  alerts: BusinessAlert[];
};

export function fetchAlerts(): Promise<BusinessAlertList> {
  return apiGet<BusinessAlertList>("/api/v1/alerts");
}

export function alertErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) {
    return error.detail ?? "Business alerts are not published.";
  }
  if (error instanceof ApiError && error.status === 503) {
    return "Warehouse is unavailable.";
  }
  return "Alerts are unavailable.";
}
