export const ORDER_STATUSES = [
  "CANCELED",
  "CLOSED",
  "COMPLETE",
  "ON_HOLD",
  "PAYMENT_REVIEW",
  "PENDING",
  "PENDING_PAYMENT",
  "PROCESSING",
  "SUSPECTED_FRAUD",
] as const;

export const ORDER_PAGE_SIZE = 50;

export type OrderListQuery = {
  market?: string;
  shippingMode?: string;
  orderStatus?: string;
  dateFrom?: string;
  dateTo?: string;
  orderRegion?: string;
  offset?: number;
};

export function orderListHref(query: OrderListQuery): string {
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
  if (query.offset && query.offset > 0) {
    params.set("offset", String(query.offset));
  }
  const text = params.toString();
  return text ? `/orders?${text}` : "/orders";
}
