import "server-only";

import { ApiError, apiGet } from "@/lib/api";

export type KpiTotals = {
  orders: number;
  units: number;
  revenue: string;
  profit: string;
  outcome_count: number;
  late_count: number;
  late_shipping_rate: string | null;
};

export type KpiSlice = KpiTotals & {
  market: string;
  shipping_mode: string;
};

export type KpiResponse = {
  snapshot_at: string;
  run_id: number;
  silver_fingerprint: string;
  market: string | null;
  shipping_mode: string | null;
  totals: KpiTotals;
  slices: KpiSlice[];
};

export function kpiPath(market?: string, shippingMode?: string): string {
  const params = new URLSearchParams();
  if (market) {
    params.set("market", market);
  }
  if (shippingMode) {
    params.set("shipping_mode", shippingMode);
  }
  const query = params.toString();
  return query ? `/api/v1/kpis?${query}` : "/api/v1/kpis";
}

export async function fetchKpis(market?: string, shippingMode?: string): Promise<KpiResponse> {
  return apiGet<KpiResponse>(kpiPath(market, shippingMode));
}

export function kpiErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 404) {
    return "Gold snapshot is not published.";
  }
  if (error instanceof ApiError && error.status === 503) {
    return "Warehouse is unavailable.";
  }
  return "Snapshot unavailable.";
}
