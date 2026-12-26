import { dashboardError, queryDate, queryOffset, queryText } from "@/lib/dashboard-route";
import { fetchOrders } from "@/lib/orders";

export async function GET(request: Request) {
  const url = new URL(request.url);
  try {
    const payload = await fetchOrders({
      market: queryText(url, "market"),
      shippingMode: queryText(url, "shipping_mode"),
      orderRegion: queryText(url, "order_region"),
      orderStatus: queryText(url, "order_status"),
      dateFrom: queryDate(url, "date_from"),
      dateTo: queryDate(url, "date_to"),
      offset: queryOffset(url),
    });
    return Response.json(payload);
  } catch (error) {
    return dashboardError(error, "Orders unavailable.");
  }
}
