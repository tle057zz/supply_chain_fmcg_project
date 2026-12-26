import type {
  ChartQuery,
  ChartResponse,
  DeliveryRiskResponse,
  FilterQuery,
  KpiResponse,
  OrderListResponse,
} from "@/lib/dashboard-types";
import { ORDER_PAGE_SIZE, type OrderListQuery } from "@/lib/order-query";

function chartParams(query: ChartQuery): URLSearchParams {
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
  return params;
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(path, { cache: "no-store" });
  if (!response.ok) {
    let detail = "Request failed.";
    try {
      const body = (await response.json()) as { detail?: unknown };
      if (typeof body.detail === "string" && body.detail.trim()) {
        detail = body.detail.trim();
      }
    } catch {
      detail = "Request failed.";
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export function fetchDashboardKpis(query: FilterQuery = {}): Promise<KpiResponse> {
  const params = new URLSearchParams();
  if (query.market) {
    params.set("market", query.market);
  }
  if (query.shippingMode) {
    params.set("shipping_mode", query.shippingMode);
  }
  const text = params.toString();
  return getJson<KpiResponse>(text ? `/api/dashboard/kpis?${text}` : "/api/dashboard/kpis");
}

export function fetchDashboardCharts(query: ChartQuery = {}): Promise<ChartResponse> {
  const text = chartParams(query).toString();
  return getJson<ChartResponse>(
    text ? `/api/dashboard/charts?${text}` : "/api/dashboard/charts",
  );
}

export function fetchDashboardOrders(query: OrderListQuery): Promise<OrderListResponse> {
  const params = chartParams({
    market: query.market,
    shippingMode: query.shippingMode,
    orderRegion: query.orderRegion,
    orderStatus: query.orderStatus,
    dateFrom: query.dateFrom,
    dateTo: query.dateTo,
  });
  params.set("limit", String(ORDER_PAGE_SIZE));
  params.set("offset", String(query.offset ?? 0));
  return getJson<OrderListResponse>(`/api/dashboard/orders?${params.toString()}`);
}

export function fetchDashboardRisk(query: FilterQuery = {}): Promise<DeliveryRiskResponse> {
  const params = chartParams({
    market: query.market,
    shippingMode: query.shippingMode,
    orderStatus: query.orderStatus,
    dateFrom: query.dateFrom,
    dateTo: query.dateTo,
  });
  params.set("limit", "10");
  return getJson<DeliveryRiskResponse>(`/api/dashboard/risk?${params.toString()}`);
}
