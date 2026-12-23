import Link from "next/link";

import { OrdersInteractiveCharts } from "@/components/interactive-charts";
import { OrderFilters } from "@/components/order-filters";
import { RiskList } from "@/components/risk-scores";
import { chartErrorMessage, fetchCharts, type ChartResponse } from "@/lib/charts";
import { formatCount, formatMoney } from "@/lib/format";
import { fetchKpis, kpiErrorMessage, type KpiResponse } from "@/lib/kpis";
import { fetchDeliveryRisk, riskErrorMessage, type DeliveryRiskResponse } from "@/lib/risk";
import {
  ORDER_PAGE_SIZE,
  ORDER_STATUSES,
  orderListHref,
  type OrderListQuery,
} from "@/lib/order-query";
import { fetchOrders, type OrderSummary } from "@/lib/orders";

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

function textOrDash(value: string | number | null): string {
  if (value === null || value === "") {
    return "—";
  }
  return String(value);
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
  let chartMessage: string | null = null;
  let risk: DeliveryRiskResponse | null = null;
  let riskMessage: string | null = null;
  try {
    catalog = await fetchKpis();
    orders = await fetchOrders(listQuery);
  } catch (error) {
    return <p className="text-sm text-zinc-500">{kpiErrorMessage(error)}</p>;
  }

  try {
    charts = await fetchCharts(listQuery.market, listQuery.shippingMode);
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
    charts ? charts.by_region.map((row) => row.order_region) : [],
    listQuery.orderRegion,
  );
  const pageStart = orders.total === 0 ? 0 : orders.offset + 1;
  const pageEnd = Math.min(orders.offset + orders.orders.length, orders.total);
  const previousOffset = Math.max(0, orders.offset - ORDER_PAGE_SIZE);
  const nextOffset = orders.offset + ORDER_PAGE_SIZE;

  return (
    <div className="flex flex-col gap-8">
      <OrderFilters
        key={[
          listQuery.market ?? "",
          listQuery.shippingMode ?? "",
          listQuery.orderStatus ?? "",
          listQuery.dateFrom ?? "",
          listQuery.dateTo ?? "",
          listQuery.orderRegion ?? "",
        ].join("|")}
        markets={markets}
        shippingModes={shippingModes}
        statuses={statuses}
        regions={regions}
        market={listQuery.market}
        shippingMode={listQuery.shippingMode}
        orderStatus={listQuery.orderStatus}
        dateFrom={listQuery.dateFrom}
        dateTo={listQuery.dateTo}
        orderRegion={listQuery.orderRegion}
      />
      <section className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-sm font-medium">Orders</h2>
          <p className="text-xs text-zinc-500">
            {orders.total === 0
              ? "No orders match this filter."
              : `${formatCount(pageStart)}–${formatCount(pageEnd)} of ${formatCount(orders.total)}`}
          </p>
        </div>
        <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
          <table className="min-w-full text-left text-sm">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="px-3 py-2 font-medium">Order</th>
                <th className="px-3 py-2 font-medium">Date</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-3 py-2 font-medium">Market</th>
                <th className="px-3 py-2 font-medium">Mode</th>
                <th className="px-3 py-2 font-medium">Units</th>
                <th className="px-3 py-2 font-medium">Revenue</th>
              </tr>
            </thead>
            <tbody>
              {orders.orders.map((order) => (
                <OrderRow key={order.order_id} order={order} />
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex gap-4 text-sm">
          {orders.offset > 0 ? (
            <Link
              href={orderListHref({ ...listQuery, offset: previousOffset })}
              className="text-zinc-500 hover:text-foreground"
            >
              Previous
            </Link>
          ) : (
            <span className="text-zinc-400">Previous</span>
          )}
          {nextOffset < orders.total ? (
            <Link
              href={orderListHref({ ...listQuery, offset: nextOffset })}
              className="text-zinc-500 hover:text-foreground"
            >
              Next
            </Link>
          ) : (
            <span className="text-zinc-400">Next</span>
          )}
        </div>
      </section>
      {charts ? (
        <OrdersInteractiveCharts charts={charts} />
      ) : (
        <p className="text-sm text-zinc-500">{chartMessage}</p>
      )}
      {risk ? (
        <RiskList
          risk={risk}
          filtered={Boolean(
            listQuery.market ||
              listQuery.shippingMode ||
              listQuery.orderStatus ||
              listQuery.dateFrom ||
              listQuery.dateTo,
          )}
        />
      ) : (
        <section className="rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800">
          <h2 className="text-sm font-medium">Risk</h2>
          <p className="mt-2 text-sm text-zinc-500">{riskMessage}</p>
        </section>
      )}
    </div>
  );
}

function OrderRow({ order }: { order: OrderSummary }) {
  return (
    <tr className="border-t border-zinc-200 dark:border-zinc-800">
      <td className="px-3 py-2">
        <Link href={`/orders/${order.order_id}`} className="font-medium hover:underline">
          {order.order_id}
        </Link>
      </td>
      <td className="px-3 py-2 whitespace-nowrap">{order.order_date}</td>
      <td className="px-3 py-2 whitespace-nowrap">{textOrDash(order.order_status)}</td>
      <td className="px-3 py-2">{textOrDash(order.market)}</td>
      <td className="px-3 py-2 whitespace-nowrap">{textOrDash(order.shipping_mode)}</td>
      <td className="px-3 py-2 tabular-nums">{formatCount(order.units)}</td>
      <td className="px-3 py-2 whitespace-nowrap tabular-nums">{formatMoney(order.revenue)}</td>
    </tr>
  );
}
