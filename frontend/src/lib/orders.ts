import "server-only";

import { apiGet } from "@/lib/api";
import { ORDER_PAGE_SIZE, type OrderListQuery } from "@/lib/order-query";

export type OrderSummary = {
  order_id: number;
  order_date: string;
  customer_id: number | null;
  order_status: string | null;
  shipping_mode: string | null;
  market: string | null;
  order_region: string | null;
  order_country: string | null;
  item_count: number;
  units: number;
  revenue: string;
  profit: string;
  days_for_shipment_scheduled: number | null;
  source_batch_id: string | null;
};

export type OrderListResponse = {
  snapshot_at: string;
  total: number;
  limit: number;
  offset: number;
  orders: OrderSummary[];
};

export type OrderItem = {
  order_item_id: number;
  product_card_id: number | null;
  shipping_mode: string | null;
  order_item_quantity: number | null;
  order_item_total: string | null;
  order_profit: string | null;
  sales: string | null;
  days_for_shipment_scheduled: number | null;
  source_batch_id: string;
};

export type ShippingOutcome = {
  order_item_id: number;
  shipping_date: string | null;
  shipping_mode: string | null;
  days_for_shipment_scheduled: number | null;
  days_for_shipping_real: number | null;
  delivery_status: string | null;
  late_delivery_risk: boolean | null;
  source_batch_id: string;
};

export type OrderDetailResponse = {
  snapshot_at: string;
  order: OrderSummary;
  items: OrderItem[];
  outcomes: ShippingOutcome[];
};

export function ordersApiPath(query: OrderListQuery): string {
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
  if (query.orderRegion) {
    params.set("order_region", query.orderRegion);
  }
  params.set("limit", String(ORDER_PAGE_SIZE));
  params.set("offset", String(query.offset ?? 0));
  return `/api/v1/orders?${params.toString()}`;
}

export async function fetchOrders(query: OrderListQuery): Promise<OrderListResponse> {
  return apiGet<OrderListResponse>(ordersApiPath(query));
}

export async function fetchOrder(orderId: number): Promise<OrderDetailResponse> {
  return apiGet<OrderDetailResponse>(`/api/v1/orders/${orderId}`);
}
