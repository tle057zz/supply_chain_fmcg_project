import { BusinessAlerts } from "@/components/business-alerts";
import { OverviewInteractiveCharts } from "@/components/interactive-charts";
import { OverviewFilters } from "@/components/overview-filters";
import { chartErrorMessage, fetchCharts, type ChartResponse } from "@/lib/charts";
import { PendingRecommendations } from "@/components/pending-recommendations";
import { alertErrorMessage, fetchAlerts, type BusinessAlertList } from "@/lib/alerts";
import { formatCount, formatMoney, formatRate } from "@/lib/format";
import { fetchKpis, kpiErrorMessage, type KpiResponse, type KpiTotals } from "@/lib/kpis";

function firstParam(value: string | string[] | undefined): string | undefined {
  const raw = Array.isArray(value) ? value[0] : value;
  const text = raw?.trim();
  return text ? text : undefined;
}

function unique(values: string[]): string[] {
  return [...new Set(values)];
}

function withSelected(options: string[], selected?: string): string[] {
  if (!selected || options.includes(selected)) {
    return options;
  }
  return [...options, selected];
}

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

export async function OverviewPanel({
  searchParams,
}: {
  searchParams: Promise<{ market?: string | string[]; shipping_mode?: string | string[] }>;
}) {
  const query = await searchParams;
  const market = firstParam(query.market);
  const shippingMode = firstParam(query.shipping_mode);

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
  let chartMessage: string | null = null;
  try {
    catalog = await fetchKpis();
    view = market || shippingMode ? await fetchKpis(market, shippingMode) : catalog;
  } catch (error) {
    kpiMessage = kpiErrorMessage(error);
  }
  try {
    charts = await fetchCharts(market, shippingMode);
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
  const filtered = Boolean(market || shippingMode);
  const scope = [market, shippingMode].filter(Boolean).join(" · ");

  return (
    <div className="flex flex-col gap-8">
      {alertSection}
      {recommendationSection}
      <OverviewFilters
        key={`${market ?? ""}|${shippingMode ?? ""}`}
        markets={markets}
        shippingModes={shippingModes}
        market={market}
        shippingMode={shippingMode}
      />
      <div className="flex flex-col gap-1">
        <p className="text-sm text-zinc-500">
          {filtered ? scope : "All markets and shipping modes"}
        </p>
        <p className="font-mono text-xs text-zinc-500">Run {view.run_id}</p>
      </div>
      <Cards totals={view.totals} filtered={filtered} />
      {charts ? (
        <OverviewInteractiveCharts charts={charts} />
      ) : (
        <p className="text-sm text-zinc-500">{chartMessage}</p>
      )}
    </div>
  );
}
