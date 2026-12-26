import { BusinessAlerts } from "@/components/business-alerts";
import { OverviewDashboard } from "@/components/overview-dashboard";
import { chartErrorMessage, fetchCharts, type ChartResponse } from "@/lib/charts";
import { PendingRecommendations } from "@/components/pending-recommendations";
import { alertErrorMessage, fetchAlerts, type BusinessAlertList } from "@/lib/alerts";
import { fetchKpis, kpiErrorMessage, type KpiResponse } from "@/lib/kpis";
import { ORDER_STATUSES } from "@/lib/order-query";

type OverviewSearch = {
  market?: string | string[];
  shipping_mode?: string | string[];
  order_status?: string | string[];
  date_from?: string | string[];
  date_to?: string | string[];
  order_region?: string | string[];
};

function firstParam(value: string | string[] | undefined): string | undefined {
  const raw = Array.isArray(value) ? value[0] : value;
  const text = raw?.trim();
  return text ? text : undefined;
}

function dateParam(value: string | string[] | undefined): string | undefined {
  const text = firstParam(value);
  if (!text || !/^\d{4}-\d{2}-\d{2}$/.test(text)) {
    return undefined;
  }
  return text;
}

function unique(values: string[]): string[] {
  return [...new Set(values)];
}

function withSelected(options: readonly string[], selected?: string): string[] {
  const values = [...options];
  if (selected && !values.includes(selected)) {
    values.push(selected);
  }
  return values;
}

export async function OverviewPanel({
  searchParams,
}: {
  searchParams: Promise<OverviewSearch>;
}) {
  const query = await searchParams;
  const market = firstParam(query.market);
  const shippingMode = firstParam(query.shipping_mode);
  const orderRegion = firstParam(query.order_region);
  const orderStatus = firstParam(query.order_status);
  const dateFrom = dateParam(query.date_from);
  const dateTo = dateParam(query.date_to);
  const extraFilter = Boolean(orderRegion || orderStatus || dateFrom || dateTo);
  const filtered = Boolean(market || shippingMode || extraFilter);

  let alerts: BusinessAlertList | null = null;
  let alertsMessage: string | null = null;
  try {
    alerts = await fetchAlerts();
  } catch (error) {
    alertsMessage = alertErrorMessage(error);
  }

  let catalog: KpiResponse | null = null;
  let view: KpiResponse | null = null;
  let kpiMessage: string | null = null;
  let charts: ChartResponse | null = null;
  let chartCatalog: ChartResponse | null = null;
  let chartMessage: string | null = null;
  try {
    catalog = await fetchKpis();
    view = market || shippingMode ? await fetchKpis(market, shippingMode) : catalog;
  } catch (error) {
    kpiMessage = kpiErrorMessage(error);
  }
  try {
    chartCatalog = await fetchCharts();
    charts = filtered
      ? await fetchCharts({
          market,
          shippingMode,
          orderRegion,
          orderStatus,
          dateFrom,
          dateTo,
        })
      : chartCatalog;
  } catch (error) {
    chartMessage = chartErrorMessage(error);
  }

  const alertSection = alertsMessage ? (
    <p className="text-sm text-zinc-500">{alertsMessage}</p>
  ) : alerts ? (
    <BusinessAlerts alerts={alerts} />
  ) : null;
  const recommendationSection = <PendingRecommendations />;

  if (!catalog || !view) {
    return (
      <div className="flex flex-col gap-8">
        {alertSection}
        {recommendationSection}
        <p className="text-sm text-zinc-500">{kpiMessage}</p>
      </div>
    );
  }

  const markets = withSelected(
    unique(catalog.slices.map((slice) => slice.market)),
    market,
  );
  const shippingModes = withSelected(
    unique(catalog.slices.map((slice) => slice.shipping_mode)),
    shippingMode,
  );
  const statuses = withSelected(ORDER_STATUSES, orderStatus);
  const regions = withSelected(
    chartCatalog ? chartCatalog.by_region.map((row) => row.order_region) : [],
    orderRegion,
  );

  return (
    <div className="flex flex-col gap-8">
      {alertSection}
      {recommendationSection}
      <OverviewDashboard
        catalog={catalog}
        initialQuery={{
          market,
          shippingMode,
          orderRegion,
          orderStatus,
          dateFrom,
          dateTo,
        }}
        initialView={view}
        initialCharts={charts}
        initialChartMessage={chartMessage}
        chartCatalog={chartCatalog}
        markets={markets}
        shippingModes={shippingModes}
        statuses={statuses}
        regions={regions}
      />
    </div>
  );
}
