import { dashboardError, queryText } from "@/lib/dashboard-route";
import { fetchKpis } from "@/lib/kpis";

export async function GET(request: Request) {
  const url = new URL(request.url);
  try {
    const payload = await fetchKpis(queryText(url, "market"), queryText(url, "shipping_mode"));
    return Response.json(payload);
  } catch (error) {
    return dashboardError(error, "Snapshot unavailable.");
  }
}
