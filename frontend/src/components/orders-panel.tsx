import { OrdersDashboard } from "@/components/orders-dashboard";
import { chartErrorMessage, fetchCharts, type ChartResponse } from "@/lib/charts";
import { fetchKpis, kpiErrorMessage, type KpiResponse } from "@/lib/kpis";
import { fetchDeliveryRisk, riskErrorMessage, type DeliveryRiskResponse } from "@/lib/risk";
import {
  ORDER_STATUSES,
  type OrderListQuery,
} from "@/lib/order-query";
import { fetchOrders } from "@/lib/orders";

type OrdersSearch = {
  market?: string | string[];
  shipping_mode?: string | string[];
  order_status?: string | string[];
  date_from?: string | string[];
  date_to?: string | string[];
  order_region?: string | string[];
  offset?: string | string[];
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

function offsetParam(value: string | string[] | undefined): number {
  const text = firstParam(value);
  const parsed = text ? Number(text) : 0;
  if (!Number.isInteger(parsed) || parsed < 0) {
    return 0;
  }
  return parsed;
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

export async function OrdersPanel({ searchParams }: { searchParams: Promise<OrdersSearch> }) {
  const query = await searchParams;
  const listQuery: OrderListQuery = {
    market: firstParam(query.market),
    shippingMode: firstParam(query.shipping_mode),
    orderStatus: firstParam(query.order_status),
    dateFrom: dateParam(query.date_from),
    dateTo: dateParam(query.date_to),
    orderRegion: firstParam(query.order_region),
    offset: offsetParam(query.offset),
  };

  let catalog: KpiResponse;
  let orders: Awaited<ReturnType<typeof fetchOrders>>;
  let charts: ChartResponse | null = null;
  let chartCatalog: ChartResponse | null = null;
  let chartMessage: string | null = null;
  let risk: DeliveryRiskResponse | null = null;
  let riskMessage: string | null = null;
  try {
    catalog = await fetchKpis();
    orders = await fetchOrders(listQuery);
  } catch (error) {
    return <p className="text-sm text-zinc-500">{kpiErrorMessage(error)}</p>;
  }

  const extraChartFilter = Boolean(
    listQuery.orderRegion || listQuery.orderStatus || listQuery.dateFrom || listQuery.dateTo,
  );
  try {
    chartCatalog = await fetchCharts({
      market: listQuery.market,
      shippingMode: listQuery.shippingMode,
    });
    charts = extraChartFilter
      ? await fetchCharts({
          market: listQuery.market,
          shippingMode: listQuery.shippingMode,
          orderRegion: listQuery.orderRegion,
          orderStatus: listQuery.orderStatus,
          dateFrom: listQuery.dateFrom,
          dateTo: listQuery.dateTo,
        })
      : chartCatalog;
  } catch (error) {
    chartMessage = chartErrorMessage(error);
  }

  try {
    risk = await fetchDeliveryRisk({
      market: listQuery.market,
      shippingMode: listQuery.shippingMode,
      orderStatus: listQuery.orderStatus,
      dateFrom: listQuery.dateFrom,
      dateTo: listQuery.dateTo,
      limit: 10,
    });
  } catch (error) {
    riskMessage = riskErrorMessage(error);
  }

  const markets = withSelected(
    unique(catalog.slices.map((slice) => slice.market)),
    listQuery.market,
  );
  const shippingModes = withSelected(
    unique(catalog.slices.map((slice) => slice.shipping_mode)),
    listQuery.shippingMode,
  );
  const statuses = withSelected(ORDER_STATUSES, listQuery.orderStatus);
  const regions = withSelected(
    chartCatalog ? chartCatalog.by_region.map((row) => row.order_region) : [],
    listQuery.orderRegion,
  );

  return (
    <OrdersDashboard
      initialQuery={listQuery}
      initialOrders={orders}
      initialCharts={charts}
      initialChartCatalog={chartCatalog}
      initialRisk={risk}
      initialRiskMessage={riskMessage}
      initialChartMessage={chartMessage}
      markets={markets}
      shippingModes={shippingModes}
      statuses={statuses}
      regions={regions}
    />
  );
}
