import { fetchCharts } from "@/lib/charts";
import { dashboardError, queryDate, queryText } from "@/lib/dashboard-route";

export async function GET(request: Request) {
  const url = new URL(request.url);
  try {
    const payload = await fetchCharts({
      market: queryText(url, "market"),
      shippingMode: queryText(url, "shipping_mode"),
      orderRegion: queryText(url, "order_region"),
      orderStatus: queryText(url, "order_status"),
      dateFrom: queryDate(url, "date_from"),
      dateTo: queryDate(url, "date_to"),
    });
    return Response.json(payload);
  } catch (error) {
    return dashboardError(error, "Chart metrics unavailable.");
  }
}
