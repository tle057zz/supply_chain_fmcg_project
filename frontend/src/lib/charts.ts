import "server-only";

import { ApiError, apiGet } from "@/lib/api";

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

export type ChartResponse = {
  snapshot_at: string;
  market: string | null;
  shipping_mode: string | null;
  snapshot_late_rate: string | null;
  late_by_mode: ChartModeRow[];
  duration_by_mode: ChartModeRow[];
  market_mode: ChartMarketModeRow[];
  monthly: ChartMonthRow[];
  by_region: ChartRegionRow[];
};

export function chartsPath(market?: string, shippingMode?: string): string {
  const params = new URLSearchParams();
  if (market) {
    params.set("market", market);
  }
  if (shippingMode) {
    params.set("shipping_mode", shippingMode);
  }
  const query = params.toString();
  return query ? `/api/v1/charts?${query}` : "/api/v1/charts";
}

export async function fetchCharts(
  market?: string,
  shippingMode?: string,
): Promise<ChartResponse> {
  return apiGet<ChartResponse>(chartsPath(market, shippingMode));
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
