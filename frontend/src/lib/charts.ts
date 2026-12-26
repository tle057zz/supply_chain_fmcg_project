import "server-only";

import { ApiError, apiGet } from "@/lib/api";
import type { KpiTotals } from "@/lib/kpis";

export type ChartModeRow = {
  shipping_mode: string;
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
  avg_scheduled_days: string | null;
  avg_real_days: string | null;
  duration_count: number;
  slower_count: number;
  equal_count: number;
  faster_count: number;
};

export type ChartMarketModeRow = {
  market: string;
  shipping_mode: string;
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
};

export type ChartMonthRow = {
  month_start: string;
  month_end: string;
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
};

export type ChartRegionRow = {
  order_region: string;
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
};

export type ChartQuery = {
  market?: string;
  shippingMode?: string;
  orderRegion?: string;
  orderStatus?: string;
  dateFrom?: string;
  dateTo?: string;
};

export type ChartResponse = {
  snapshot_at: string;
  market: string | null;
  shipping_mode: string | null;
  order_region: string | null;
  order_status: string | null;
  date_from: string | null;
  date_to: string | null;
  snapshot_late_rate: string | null;
  totals: KpiTotals;
  late_by_mode: ChartModeRow[];
  duration_by_mode: ChartModeRow[];
  market_mode: ChartMarketModeRow[];
  monthly: ChartMonthRow[];
  by_region: ChartRegionRow[];
};

export function chartsPath(query: ChartQuery = {}): string {
  const params = new URLSearchParams();
  if (query.market) {
    params.set("market", query.market);
  }
  if (query.shippingMode) {
    params.set("shipping_mode", query.shippingMode);
  }
  if (query.orderRegion) {
    params.set("order_region", query.orderRegion);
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
  const text = params.toString();
  return text ? `/api/v1/charts?${text}` : "/api/v1/charts";
}

export async function fetchCharts(query: ChartQuery = {}): Promise<ChartResponse> {
  return apiGet<ChartResponse>(chartsPath(query));
}

export function chartErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) {
    return error.detail ?? "Chart metrics are not published.";
  }
  if (error instanceof ApiError && error.status === 503) {
    return "Warehouse is unavailable.";
  }
  return "Chart metrics unavailable.";
}
