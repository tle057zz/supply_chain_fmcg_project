import "server-only";

import { ApiError, apiGet } from "@/lib/api";

export type DeliveryRiskPrediction = {
  order_id: number;
  order_date: string;
  market: string | null;
  shipping_mode: string;
  revenue: string;
  risk_score: string;
  baseline_scope: string;
  baseline_outcome_count: number;
  baseline_late_count: number;
  above_threshold: boolean;
};

export type DeliveryRiskResponse = {
  snapshot_at: string;
  model_version: string;
  min_sample_size: number;
  threshold_rule: string;
  threshold_rate: string;
  total: number;
  above_threshold_total: number;
  limit: number;
  offset: number;
  predictions: DeliveryRiskPrediction[];
};

export type DeliveryRiskQuery = {
  market?: string;
  shippingMode?: string;
  orderStatus?: string;
  dateFrom?: string;
  dateTo?: string;
  orderId?: number;
  limit?: number;
};

export function deliveryRiskPath(query: DeliveryRiskQuery = {}): string {
  const params = new URLSearchParams();
  if (query.market) {
    params.set("market", query.market);
  }
  if (query.shippingMode) {
    params.set("shipping_mode", query.shippingMode);
  }
  if (query.orderStatus) {
    params.set("order_status", query.orderStatus);
  }
  if (query.dateFrom) {
    params.set("date_from", query.dateFrom);
  }
  if (query.dateTo) {
    params.set("date_to", query.dateTo);
  }
  if (query.orderId !== undefined) {
    params.set("order_id", String(query.orderId));
  }
  params.set("limit", String(query.limit ?? 10));
  const qs = params.toString();
  return `/api/v1/predictions/delivery-risk?${qs}`;
}

export async function fetchDeliveryRisk(
  query: DeliveryRiskQuery = {},
): Promise<DeliveryRiskResponse> {
  return apiGet<DeliveryRiskResponse>(deliveryRiskPath(query));
}

export function riskErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.detail) {
    return error.detail;
  }
  return "Risk scores are unavailable.";
}
