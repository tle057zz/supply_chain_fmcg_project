import { dashboardError, queryDate, queryText } from "@/lib/dashboard-route";
import { fetchDeliveryRisk } from "@/lib/risk";

export async function GET(request: Request) {
  const url = new URL(request.url);
  try {
    const payload = await fetchDeliveryRisk({
      market: queryText(url, "market"),
      shippingMode: queryText(url, "shipping_mode"),
      orderStatus: queryText(url, "order_status"),
      dateFrom: queryDate(url, "date_from"),
      dateTo: queryDate(url, "date_to"),
      limit: 10,
    });
    return Response.json(payload);
  } catch (error) {
    return dashboardError(error, "Risk scores are unavailable.");
  }
}
