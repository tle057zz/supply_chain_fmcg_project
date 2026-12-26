"use client";

import { useState } from "react";

import { FilterProgress } from "@/components/filter-progress";
import { OverviewInteractiveCharts } from "@/components/interactive-charts";
import { OverviewFilters, overviewHref } from "@/components/overview-filters";
import {
  fetchDashboardCharts,
  fetchDashboardKpis,
} from "@/lib/dashboard-client";
import type {
  ChartResponse,
  FilterQuery,
  KpiResponse,
  KpiTotals,
} from "@/lib/dashboard-types";
import {
  cloneSteps,
  failRunningStep,
  markStep,
  OVERVIEW_APPLY_STEPS,
  type FilterProgressStep,
} from "@/lib/filter-progress";
import { formatCount, formatMoney, formatRate } from "@/lib/format";

function averageOrderValue(revenue: string, orders: number): string {
  if (orders <= 0) {
    return "—";
  }
  const parsed = Number(revenue);
  if (!Number.isFinite(parsed)) {
    return "—";
  }
  return formatMoney((parsed / orders).toFixed(2));
}

function Cards({ totals, filtered }: { totals: KpiTotals; filtered: boolean }) {
  const late =
    totals.late_shipping_rate === null ? "—" : formatRate(totals.late_shipping_rate);
  const lateDetail =
    totals.outcome_count > 0
      ? `${formatCount(totals.late_count)} of ${formatCount(totals.outcome_count)} outcomes`
      : "No shipping outcomes";
  const cards = [
    { label: "Orders", value: formatCount(totals.orders), detail: filtered ? "Matching slices" : "Published snapshot" },
    { label: "Units", value: formatCount(totals.units), detail: "Ordered units" },
    { label: "Revenue", value: formatMoney(totals.revenue), detail: "Order item total" },
    { label: "Profit", value: formatMoney(totals.profit), detail: "Order profit" },
    { label: "Late shipping rate", value: late, detail: lateDetail },
    {
      label: "Average order value",
      value: averageOrderValue(totals.revenue, totals.orders),
      detail: "Revenue per order",
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
      {cards.map((card) => (
        <article
          key={card.label}
          className="rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800"
        >
          <h2 className="text-xs text-zinc-500">{card.label}</h2>
          <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums">{card.value}</p>
          <p className="mt-1 text-xs text-zinc-500">{card.detail}</p>
        </article>
      ))}
    </div>
  );
}

function extraFilter(query: FilterQuery): boolean {
  return Boolean(query.orderRegion || query.orderStatus || query.dateFrom || query.dateTo);
}

function scopeText(query: FilterQuery): string {
  return [
    query.market,
    query.shippingMode,
    query.orderRegion,
    query.orderStatus,
    query.dateFrom,
    query.dateTo,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function OverviewDashboard({
  catalog,
  initialQuery,
  initialView,
  initialCharts,
  initialChartMessage,
  chartCatalog,
  markets,
  shippingModes,
  statuses,
  regions,
}: {
  catalog: KpiResponse;
  initialQuery: FilterQuery;
  initialView: KpiResponse;
  initialCharts: ChartResponse | null;
  initialChartMessage: string | null;
  chartCatalog: ChartResponse | null;
  markets: string[];
  shippingModes: string[];
  statuses: string[];
  regions: string[];
}) {
  const [query, setQuery] = useState(initialQuery);
  const [view, setView] = useState(initialView);
  const [charts, setCharts] = useState(initialCharts);
  const [chartMessage, setChartMessage] = useState<string | null>(initialChartMessage);
  const [steps, setSteps] = useState<FilterProgressStep[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filtered = Boolean(
    query.market ||
      query.shippingMode ||
      query.orderRegion ||
      query.orderStatus ||
      query.dateFrom ||
      query.dateTo,
  );
  const extra = extraFilter(query);
  const totals = extra && charts ? charts.totals : view.totals;

  async function onApply(next: FilterQuery) {
    setBusy(true);
    setError(null);
    setChartMessage(null);
    let nextSteps = cloneSteps(OVERVIEW_APPLY_STEPS);
    nextSteps = markStep(nextSteps, "filters", "running");
    setSteps(nextSteps);
    try {
      nextSteps = markStep(nextSteps, "filters", "done");
      nextSteps = markStep(nextSteps, "kpis", "running");
      setSteps(nextSteps);
      const nextView =
        next.market || next.shippingMode
          ? await fetchDashboardKpis(next)
          : catalog;
      nextSteps = markStep(nextSteps, "kpis", "done");
      nextSteps = markStep(nextSteps, "charts", "running");
      setSteps(nextSteps);
      const nextFiltered = Boolean(
        next.market ||
          next.shippingMode ||
          next.orderRegion ||
          next.orderStatus ||
          next.dateFrom ||
          next.dateTo,
      );
      let nextCharts: ChartResponse | null = chartCatalog;
      try {
        nextCharts = nextFiltered ? await fetchDashboardCharts(next) : chartCatalog;
      } catch (chartError) {
        nextCharts = null;
        setChartMessage(
          chartError instanceof Error ? chartError.message : "Chart metrics unavailable.",
        );
      }
      nextSteps = markStep(nextSteps, "charts", nextCharts || !nextFiltered ? "done" : "failed");
      nextSteps = markStep(nextSteps, "overview", "running");
      setSteps(nextSteps);
      setQuery(next);
      setView(nextView);
      setCharts(nextCharts);
      window.history.pushState(null, "", overviewHref(next));
      if (nextCharts || !nextFiltered) {
        setSteps([]);
      } else {
        nextSteps = markStep(nextSteps, "overview", "done");
        setSteps(nextSteps);
      }
    } catch (applyError) {
      setError(applyError instanceof Error ? applyError.message : "Snapshot unavailable.");
      setSteps(failRunningStep(nextSteps));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-col gap-3">
        <OverviewFilters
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
          regions={regions}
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
      <div className="flex flex-col gap-1">
        <p className="text-sm text-zinc-500">
          {filtered ? scopeText(query) : "All markets and shipping modes"}
        </p>
        <p className="font-mono text-xs text-zinc-500">Run {view.run_id}</p>
      </div>
      {extra && !charts ? (
        <p className="text-sm text-zinc-500">{chartMessage}</p>
      ) : (
        <Cards totals={totals} filtered={filtered} />
      )}
      {charts ? (
        <OverviewInteractiveCharts charts={charts} />
      ) : (
        <p className="text-sm text-zinc-500">{chartMessage}</p>
      )}
    </div>
  );
}
