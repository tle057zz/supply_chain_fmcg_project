"use client";

import Link from "next/link";
import { useState } from "react";

import { FilterProgress } from "@/components/filter-progress";
import { OrdersInteractiveCharts } from "@/components/interactive-charts";
import { OrderFilters } from "@/components/order-filters";
import { RiskList } from "@/components/risk-scores";
import {
  fetchDashboardCharts,
  fetchDashboardOrders,
  fetchDashboardRisk,
} from "@/lib/dashboard-client";
import type {
  ChartResponse,
  DeliveryRiskResponse,
  FilterQuery,
  OrderListResponse,
  OrderSummary,
} from "@/lib/dashboard-types";
import {
  cloneSteps,
  failRunningStep,
  markStep,
  ORDERS_APPLY_STEPS,
  type FilterProgressStep,
} from "@/lib/filter-progress";
import { formatCount, formatMoney } from "@/lib/format";
import { ORDER_PAGE_SIZE, orderListHref, type OrderListQuery } from "@/lib/order-query";

function textOrDash(value: string | number | null): string {
  if (value === null || value === "") {
    return "—";
  }
  return String(value);
}

function extraChartFilter(query: FilterQuery): boolean {
  return Boolean(query.orderRegion || query.orderStatus || query.dateFrom || query.dateTo);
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

export function OrdersDashboard({
  initialQuery,
  initialOrders,
  initialCharts,
  initialChartCatalog,
  initialRisk,
  initialRiskMessage,
  initialChartMessage,
  markets,
  shippingModes,
  statuses,
  regions,
}: {
  initialQuery: OrderListQuery;
  initialOrders: OrderListResponse;
  initialCharts: ChartResponse | null;
  initialChartCatalog: ChartResponse | null;
  initialRisk: DeliveryRiskResponse | null;
  initialRiskMessage: string | null;
  initialChartMessage: string | null;
  markets: string[];
  shippingModes: string[];
  statuses: string[];
  regions: string[];
}) {
  const [query, setQuery] = useState<OrderListQuery>(initialQuery);
  const [orders, setOrders] = useState(initialOrders);
  const [charts, setCharts] = useState(initialCharts);
  const [chartCatalog, setChartCatalog] = useState(initialChartCatalog);
  const [risk, setRisk] = useState(initialRisk);
  const [chartMessage, setChartMessage] = useState(initialChartMessage);
  const [riskMessage, setRiskMessage] = useState(initialRiskMessage);
  const [regionOptions, setRegionOptions] = useState(regions);
  const [steps, setSteps] = useState<FilterProgressStep[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const pageStart = orders.total === 0 ? 0 : orders.offset + 1;
  const pageEnd = Math.min(orders.offset + orders.orders.length, orders.total);
  const previousOffset = Math.max(0, orders.offset - ORDER_PAGE_SIZE);
  const nextOffset = orders.offset + ORDER_PAGE_SIZE;

  async function onApply(next: FilterQuery) {
    setBusy(true);
    setError(null);
    let nextSteps = cloneSteps(ORDERS_APPLY_STEPS);
    nextSteps = markStep(nextSteps, "filters", "running");
    setSteps(nextSteps);
    const nextQuery: OrderListQuery = { ...next, offset: 0 };
    try {
      nextSteps = markStep(nextSteps, "filters", "done");
      nextSteps = markStep(nextSteps, "orders", "running");
      setSteps(nextSteps);
      const nextOrders = await fetchDashboardOrders(nextQuery);
      nextSteps = markStep(nextSteps, "orders", "done");
      nextSteps = markStep(nextSteps, "charts", "running");
      setSteps(nextSteps);
      let nextCatalog = chartCatalog;
      let nextCharts: ChartResponse | null = null;
      let nextChartMessage: string | null = null;
      try {
        nextCatalog = await fetchDashboardCharts({
          market: next.market,
          shippingMode: next.shippingMode,
        });
        nextCharts = extraChartFilter(next)
          ? await fetchDashboardCharts(next)
          : nextCatalog;
      } catch (chartError) {
        nextChartMessage =
          chartError instanceof Error ? chartError.message : "Chart metrics unavailable.";
      }
      nextSteps = markStep(nextSteps, "charts", nextCharts ? "done" : "failed");
      nextSteps = markStep(nextSteps, "risk", "running");
      setSteps(nextSteps);
      let nextRisk: DeliveryRiskResponse | null = null;
      let nextRiskMessage: string | null = null;
      try {
        nextRisk = await fetchDashboardRisk(next);
      } catch (riskError) {
        nextRiskMessage =
          riskError instanceof Error ? riskError.message : "Risk scores are unavailable.";
      }
      nextSteps = markStep(nextSteps, "risk", nextRisk ? "done" : "failed");
      nextSteps = markStep(nextSteps, "page", "running");
      setSteps(nextSteps);
      setQuery(nextQuery);
      setOrders(nextOrders);
      setCharts(nextCharts);
      setChartCatalog(nextCatalog);
      setRisk(nextRisk);
      setChartMessage(nextChartMessage);
      setRiskMessage(nextRiskMessage);
      if (nextCatalog) {
        const nextRegions = nextCatalog.by_region.map((row) => row.order_region);
        if (next.orderRegion && !nextRegions.includes(next.orderRegion)) {
          nextRegions.push(next.orderRegion);
        }
        setRegionOptions(nextRegions);
      }
      window.history.pushState(null, "", orderListHref(nextQuery));
      nextSteps = markStep(nextSteps, "page", "done");
      setSteps([]);
    } catch (applyError) {
      setError(applyError instanceof Error ? applyError.message : "Orders unavailable.");
      setSteps(failRunningStep(nextSteps));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        <OrderFilters
          key={[
            query.market ?? "",
            query.shippingMode ?? "",
            query.orderStatus ?? "",
            query.dateFrom ?? "",
            query.dateTo ?? "",
            query.orderRegion ?? "",
          ].join("|")}
          markets={markets}
          shippingModes={shippingModes}
          statuses={statuses}
          regions={regionOptions}
          market={query.market}
          shippingMode={query.shippingMode}
          orderStatus={query.orderStatus}
          dateFrom={query.dateFrom}
          dateTo={query.dateTo}
          orderRegion={query.orderRegion}
          busy={busy}
          onApply={onApply}
        />
        {steps.length > 0 ? <FilterProgress steps={steps} /> : null}
        {error ? <p className="text-sm text-zinc-500">{error}</p> : null}
      </div>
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
              href={orderListHref({ ...query, offset: previousOffset })}
              className="text-zinc-500 hover:text-foreground"
            >
              Previous
            </Link>
          ) : (
            <span className="text-zinc-400">Previous</span>
          )}
          {nextOffset < orders.total ? (
            <Link
              href={orderListHref({ ...query, offset: nextOffset })}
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
            query.market ||
              query.shippingMode ||
              query.orderStatus ||
              query.dateFrom ||
              query.dateTo,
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
