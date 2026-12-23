"use client";

import Link from "next/link";
import { useMemo, useState, type ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatCount, formatMoney, formatRate } from "@/lib/format";
import type {
  ChartMarketModeRow,
  ChartModeRow,
  ChartMonthRow,
  ChartRegionRow,
  ChartResponse,
} from "@/lib/charts";
import { orderListHref } from "@/lib/order-query";

type Figure = {
  title: string;
  href: string;
  rows: { label: string; value: string }[];
};

const axisTick = { fill: "#a1a1aa", fontSize: 11 };
const palette = ["#38bdf8", "#fbbf24", "#a78bfa", "#34d399", "#fb7185"];

function barPayload<T>(entry: unknown): T | null {
  if (!entry || typeof entry !== "object") {
    return null;
  }
  const record = entry as { payload?: T } & T;
  return record.payload ?? record;
}

function labelText(value: unknown, format: (text: string) => string): string {
  if (value === null || value === undefined || value === "") {
    return "";
  }
  return format(String(value));
}

function ChartFrame({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <h2 className="text-sm font-medium">{title}</h2>
      <p className="mt-1 text-xs text-zinc-500">Click a column or label to see the current figures.</p>
      <div className="mt-4 h-72">{children}</div>
    </section>
  );
}

function moneyTick(value: number): string {
  const absolute = Math.abs(value);
  if (absolute >= 1000) {
    return `$${Math.round(value / 1000)}k`;
  }
  return `$${Math.round(value)}`;
}

function monthLabel(value: string): string {
  return value.slice(0, 7);
}

function modeFigure(row: ChartModeRow, market?: string | null): Figure {
  return {
    title: [market, row.shipping_mode].filter(Boolean).join(" · "),
    href: orderListHref({
      market: market ?? undefined,
      shippingMode: row.shipping_mode,
    }),
    rows: [
      { label: "Orders", value: formatCount(row.orders) },
      { label: "Revenue", value: formatMoney(row.revenue) },
      { label: "Profit", value: formatMoney(row.profit) },
      {
        label: "Late shipping rate",
        value: row.late_shipping_rate === null ? "—" : formatRate(row.late_shipping_rate),
      },
      {
        label: "Late outcomes",
        value: `${formatCount(row.late_count)} of ${formatCount(row.outcome_count)}`,
      },
      {
        label: "Scheduled days",
        value: row.avg_scheduled_days ?? "—",
      },
      {
        label: "Real days",
        value: row.avg_real_days ?? "—",
      },
    ],
  };
}

function marketModeFigure(row: ChartMarketModeRow): Figure {
  return {
    title: `${row.market} · ${row.shipping_mode}`,
    href: orderListHref({ market: row.market, shippingMode: row.shipping_mode }),
    rows: [
      { label: "Orders", value: formatCount(row.orders) },
      { label: "Revenue", value: formatMoney(row.revenue) },
      { label: "Profit", value: formatMoney(row.profit) },
      {
        label: "Late shipping rate",
        value: row.late_shipping_rate === null ? "—" : formatRate(row.late_shipping_rate),
      },
      {
        label: "Late outcomes",
        value: `${formatCount(row.late_count)} of ${formatCount(row.outcome_count)}`,
      },
    ],
  };
}

function monthFigure(row: ChartMonthRow, market?: string | null, shippingMode?: string | null): Figure {
  return {
    title: monthLabel(row.month_start),
    href: orderListHref({
      market: market ?? undefined,
      shippingMode: shippingMode ?? undefined,
      dateFrom: row.month_start,
      dateTo: row.month_end,
    }),
    rows: [
      { label: "Orders", value: formatCount(row.orders) },
      { label: "Revenue", value: formatMoney(row.revenue) },
      { label: "Profit", value: formatMoney(row.profit) },
      {
        label: "Late shipping rate",
        value: row.late_shipping_rate === null ? "—" : formatRate(row.late_shipping_rate),
      },
      {
        label: "Late outcomes",
        value: `${formatCount(row.late_count)} of ${formatCount(row.outcome_count)}`,
      },
    ],
  };
}

function regionFigure(row: ChartRegionRow, market?: string | null): Figure {
  return {
    title: row.order_region,
    href: orderListHref({
      market: market ?? undefined,
      orderRegion: row.order_region,
    }),
    rows: [
      { label: "Orders", value: formatCount(row.orders) },
      { label: "Revenue", value: formatMoney(row.revenue) },
      { label: "Profit", value: formatMoney(row.profit) },
      {
        label: "Late shipping rate",
        value: row.late_shipping_rate === null ? "—" : formatRate(row.late_shipping_rate),
      },
    ],
  };
}

function FigurePanel({ figure }: { figure: Figure | null }) {
  if (!figure) {
    return (
      <section className="rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <h2 className="text-sm font-medium">Selected figures</h2>
        <p className="mt-2 text-sm text-zinc-500">
          Click a column or data label to inspect the published numbers for that slice.
        </p>
      </section>
    );
  }
  return (
    <section className="rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">{figure.title}</h2>
        <Link href={figure.href} className="text-sm text-zinc-500 hover:text-foreground">
          View orders
        </Link>
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        {figure.rows.map((row) => (
          <div key={row.label}>
            <dt className="text-xs text-zinc-500">{row.label}</dt>
            <dd className="tabular-nums">{row.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export function OverviewInteractiveCharts({ charts }: { charts: ChartResponse }) {
  const [figure, setFigure] = useState<Figure | null>(null);
  const snapshotRate =
    charts.snapshot_late_rate === null ? undefined : Number(charts.snapshot_late_rate);
  const modeRows = charts.late_by_mode.map((row) => ({
    ...row,
    lateRate: row.late_shipping_rate === null ? null : Number(row.late_shipping_rate),
    revenueValue: Number(row.revenue),
    profitValue: Number(row.profit),
  }));
  const monthRows = charts.monthly.map((row) => ({
    ...row,
    label: monthLabel(row.month_start),
    lateRate: row.late_shipping_rate === null ? null : Number(row.late_shipping_rate),
    revenueValue: Number(row.revenue),
  }));
  const regionRows = charts.by_region.slice(0, 12).map((row) => ({
    ...row,
    revenueValue: Number(row.revenue),
  }));
  const markets = [...new Set(charts.market_mode.map((row) => row.market))];
  const marketModeRows = useMemo(() => {
    const modes = [...new Set(charts.market_mode.map((row) => row.shipping_mode))];
    return modes.map((mode) => {
      const row: Record<string, string | number | null> = { mode };
      for (const market of markets) {
        const match = charts.market_mode.find(
          (slice) => slice.market === market && slice.shipping_mode === mode,
        );
        row[market] = match ? Number(match.revenue) : null;
      }
      return row;
    });
  }, [charts.market_mode, markets]);

  return (
    <div className="flex flex-col gap-4">
      <FigurePanel figure={figure} />
      <ChartFrame title="Late shipping rate by shipping mode">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={modeRows} margin={{ top: 16, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="shipping_mode" interval={0} angle={-20} textAnchor="end" height={56} tick={axisTick} />
            <YAxis
              tickFormatter={(value: number) => formatRate(String(value))}
              tick={{ fill: "#a1a1aa", fontSize: 12 }}
              width={48}
              domain={[0, 1]}
            />
            <Tooltip formatter={(value) => formatRate(String(value ?? ""))} />
            {snapshotRate !== undefined ? (
              <ReferenceLine y={snapshotRate} stroke="#a1a1aa" strokeDasharray="4 4" />
            ) : null}
            <Bar
              dataKey="lateRate"
              fill="#38bdf8"
              radius={[3, 3, 0, 0]}
              cursor="pointer"
              onClick={(entry) => {
                const payload = barPayload<{ shipping_mode: string }>(entry);
                const row = charts.late_by_mode.find(
                  (item) => item.shipping_mode === payload?.shipping_mode,
                );
                if (row) {
                  setFigure(modeFigure(row, charts.market));
                }
              }}
            >
              <LabelList
                dataKey="lateRate"
                position="top"
                formatter={(value) => labelText(value, formatRate)}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Monthly late shipping rate">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={monthRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="label" interval={2} tick={axisTick} />
            <YAxis
              tickFormatter={(value: number) => formatRate(String(value))}
              tick={{ fill: "#a1a1aa", fontSize: 12 }}
              width={48}
              domain={[0, 1]}
            />
            <Tooltip formatter={(value) => formatRate(String(value ?? ""))} />
            {snapshotRate !== undefined ? (
              <ReferenceLine y={snapshotRate} stroke="#a1a1aa" strokeDasharray="4 4" />
            ) : null}
            <Line
              type="monotone"
              dataKey="lateRate"
              stroke="#fbbf24"
              strokeWidth={2}
              dot={{ r: 3, cursor: "pointer" }}
              activeDot={{
                r: 5,
                cursor: "pointer",
                onClick: (_, payload) => {
                  const point = payload as { payload?: ChartMonthRow & { label: string } };
                  const month = point.payload?.month_start;
                  const row = charts.monthly.find((item) => item.month_start === month);
                  if (row) {
                    setFigure(monthFigure(row, charts.market, charts.shipping_mode));
                  }
                },
              }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Monthly revenue and orders">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={monthRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="label" interval={2} tick={axisTick} />
            <YAxis yAxisId="revenue" tickFormatter={moneyTick} tick={{ fill: "#a1a1aa", fontSize: 12 }} width={48} />
            <YAxis yAxisId="orders" orientation="right" tick={{ fill: "#a1a1aa", fontSize: 12 }} width={40} />
            <Tooltip
              formatter={(value, name) =>
                name === "Revenue" ? formatMoney(String(value ?? "")) : formatCount(Number(value ?? 0))
              }
            />
            <Legend />
            <Line
              yAxisId="revenue"
              type="monotone"
              dataKey="revenueValue"
              name="Revenue"
              stroke="#38bdf8"
              strokeWidth={2}
              dot={{ r: 3, cursor: "pointer" }}
              activeDot={{
                r: 5,
                cursor: "pointer",
                onClick: (_, payload) => {
                  const point = payload as { payload?: ChartMonthRow };
                  const row = charts.monthly.find(
                    (item) => item.month_start === point.payload?.month_start,
                  );
                  if (row) {
                    setFigure(monthFigure(row, charts.market, charts.shipping_mode));
                  }
                },
              }}
            />
            <Line
              yAxisId="orders"
              type="monotone"
              dataKey="orders"
              name="Orders"
              stroke="#a78bfa"
              strokeWidth={2}
              dot={{ r: 3, cursor: "pointer" }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Revenue by region">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={regionRows}
            layout="vertical"
            margin={{ top: 8, right: 16, left: 8, bottom: 8 }}
          >
            <CartesianGrid stroke="#3f3f46" horizontal={false} />
            <XAxis type="number" tickFormatter={moneyTick} tick={{ fill: "#a1a1aa", fontSize: 12 }} />
            <YAxis type="category" dataKey="order_region" width={120} tick={axisTick} />
            <Tooltip formatter={(value) => formatMoney(String(value ?? ""))} />
            <Bar
              dataKey="revenueValue"
              fill="#34d399"
              radius={[0, 3, 3, 0]}
              cursor="pointer"
              onClick={(entry) => {
                const payload = barPayload<{ order_region: string }>(entry);
                const row = charts.by_region.find((item) => item.order_region === payload?.order_region);
                if (row) {
                  setFigure(regionFigure(row, charts.market));
                }
              }}
            >
              <LabelList
                dataKey="revenueValue"
                position="right"
                formatter={(value) => labelText(value, (text) => moneyTick(Number(text)))}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Revenue by market and shipping mode">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={marketModeRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="mode" interval={0} angle={-20} textAnchor="end" height={56} tick={axisTick} />
            <YAxis tickFormatter={moneyTick} tick={{ fill: "#a1a1aa", fontSize: 12 }} width={48} />
            <Tooltip formatter={(value) => formatMoney(String(value ?? ""))} />
            <Legend />
            {markets.map((market, index) => (
              <Bar
                key={market}
                dataKey={market}
                fill={palette[index % palette.length]}
                radius={[3, 3, 0, 0]}
                cursor="pointer"
                onClick={(entry) => {
                  const payload = barPayload<{ mode: string }>(entry);
                  const row = charts.market_mode.find(
                    (item) => item.market === market && item.shipping_mode === payload?.mode,
                  );
                  if (row) {
                    setFigure(marketModeFigure(row));
                  }
                }}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
    </div>
  );
}

export function OrdersInteractiveCharts({ charts }: { charts: ChartResponse }) {
  const [figure, setFigure] = useState<Figure | null>(null);
  const snapshotRate =
    charts.snapshot_late_rate === null ? undefined : Number(charts.snapshot_late_rate);
  const modeRows = charts.late_by_mode.map((row) => ({
    ...row,
    lateRate: row.late_shipping_rate === null ? null : Number(row.late_shipping_rate),
  }));
  const durationRows = charts.duration_by_mode.map((row) => ({
    ...row,
    scheduled: row.avg_scheduled_days === null ? null : Number(row.avg_scheduled_days),
    real: row.avg_real_days === null ? null : Number(row.avg_real_days),
  }));
  const monthRows = charts.monthly.map((row) => ({
    ...row,
    label: monthLabel(row.month_start),
    lateRate: row.late_shipping_rate === null ? null : Number(row.late_shipping_rate),
  }));

  return (
    <div className="flex flex-col gap-4">
      <FigurePanel figure={figure} />
      <ChartFrame title="Late shipping rate by shipping mode">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={modeRows} margin={{ top: 16, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="shipping_mode" interval={0} angle={-20} textAnchor="end" height={56} tick={axisTick} />
            <YAxis
              tickFormatter={(value: number) => formatRate(String(value))}
              tick={{ fill: "#a1a1aa", fontSize: 12 }}
              width={48}
              domain={[0, 1]}
            />
            <Tooltip formatter={(value) => formatRate(String(value ?? ""))} />
            {snapshotRate !== undefined ? (
              <ReferenceLine y={snapshotRate} stroke="#a1a1aa" strokeDasharray="4 4" />
            ) : null}
            <Bar
              dataKey="lateRate"
              fill="#38bdf8"
              radius={[3, 3, 0, 0]}
              cursor="pointer"
              onClick={(entry) => {
                const payload = barPayload<{ shipping_mode: string }>(entry);
                const row = charts.late_by_mode.find(
                  (item) => item.shipping_mode === payload?.shipping_mode,
                );
                if (row) {
                  setFigure(modeFigure(row, charts.market));
                }
              }}
            >
              <LabelList
                dataKey="lateRate"
                position="top"
                formatter={(value) => labelText(value, formatRate)}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Scheduled vs real shipping days">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={durationRows} margin={{ top: 16, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="shipping_mode" interval={0} angle={-20} textAnchor="end" height={56} tick={axisTick} />
            <YAxis tick={{ fill: "#a1a1aa", fontSize: 12 }} width={40} />
            <Tooltip />
            <Legend />
            <Bar
              dataKey="scheduled"
              name="Scheduled days"
              fill="#38bdf8"
              radius={[3, 3, 0, 0]}
              cursor="pointer"
              onClick={(entry) => {
                const payload = barPayload<{ shipping_mode: string }>(entry);
                const row = charts.duration_by_mode.find(
                  (item) => item.shipping_mode === payload?.shipping_mode,
                );
                if (row) {
                  setFigure(modeFigure(row, charts.market));
                }
              }}
            >
              <LabelList dataKey="scheduled" position="top" />
            </Bar>
            <Bar
              dataKey="real"
              name="Real days"
              fill="#fbbf24"
              radius={[3, 3, 0, 0]}
              cursor="pointer"
              onClick={(entry) => {
                const payload = barPayload<{ shipping_mode: string }>(entry);
                const row = charts.duration_by_mode.find(
                  (item) => item.shipping_mode === payload?.shipping_mode,
                );
                if (row) {
                  setFigure(modeFigure(row, charts.market));
                }
              }}
            >
              <LabelList dataKey="real" position="top" />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Monthly late shipping rate">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={monthRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="label" interval={2} tick={axisTick} />
            <YAxis
              tickFormatter={(value: number) => formatRate(String(value))}
              tick={{ fill: "#a1a1aa", fontSize: 12 }}
              width={48}
              domain={[0, 1]}
            />
            <Tooltip formatter={(value) => formatRate(String(value ?? ""))} />
            {snapshotRate !== undefined ? (
              <ReferenceLine y={snapshotRate} stroke="#a1a1aa" strokeDasharray="4 4" />
            ) : null}
            <Line
              type="monotone"
              dataKey="lateRate"
              stroke="#fbbf24"
              strokeWidth={2}
              dot={{ r: 3, cursor: "pointer" }}
              activeDot={{
                r: 5,
                cursor: "pointer",
                onClick: (_, payload) => {
                  const point = payload as { payload?: ChartMonthRow };
                  const row = charts.monthly.find(
                    (item) => item.month_start === point.payload?.month_start,
                  );
                  if (row) {
                    setFigure(monthFigure(row, charts.market, charts.shipping_mode));
                  }
                },
              }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartFrame>
    </div>
  );
}
