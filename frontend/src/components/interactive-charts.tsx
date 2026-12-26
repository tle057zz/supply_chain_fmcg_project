"use client";

import { useMemo, type ReactNode } from "react";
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
import type { ChartResponse } from "@/lib/charts";

const axisTick = { fill: "#a1a1aa", fontSize: 11 };
const palette = ["#38bdf8", "#fbbf24", "#a78bfa", "#34d399", "#fb7185"];

function labelText(value: unknown, format: (text: string) => string): string {
  if (value === null || value === undefined || value === "") {
    return "";
  }
  return format(String(value));
}

function ChartFrame({
  title,
  children,
  tall = false,
}: {
  title: string;
  children: ReactNode;
  tall?: boolean;
}) {
  return (
    <section className="rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <h2 className="text-sm font-medium">{title}</h2>
      <p className="mt-1 text-xs text-zinc-500">These charts follow the filter bar.</p>
      <div className={tall ? "mt-4 h-[28rem]" : "mt-4 h-72"}>{children}</div>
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

export function OverviewInteractiveCharts({ charts }: { charts: ChartResponse }) {
  const snapshotRate =
    charts.snapshot_late_rate === null ? undefined : Number(charts.snapshot_late_rate);
  const modeRows = charts.late_by_mode.map((row) => ({
    ...row,
    lateRate: row.late_shipping_rate === null ? null : Number(row.late_shipping_rate),
    profitValue: Number(row.profit),
  }));
  const monthRows = charts.monthly.map((row) => ({
    ...row,
    label: monthLabel(row.month_start),
    lateRate: row.late_shipping_rate === null ? null : Number(row.late_shipping_rate),
    revenueValue: Number(row.revenue),
    profitValue: Number(row.profit),
  }));
  const regionRows = charts.by_region.slice(0, 12).map((row) => ({
    ...row,
    revenueValue: Number(row.revenue),
  }));
  const profitRegionRows = [...charts.by_region]
    .sort((left, right) => Number(right.profit) - Number(left.profit))
    .slice(0, 12)
    .map((row) => ({
      ...row,
      profitValue: Number(row.profit),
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
  const marketModeProfitRows = useMemo(() => {
    const modes = [...new Set(charts.market_mode.map((row) => row.shipping_mode))];
    return modes.map((mode) => {
      const row: Record<string, string | number | null> = { mode };
      for (const market of markets) {
        const match = charts.market_mode.find(
          (slice) => slice.market === market && slice.shipping_mode === mode,
        );
        row[market] = match ? Number(match.profit) : null;
      }
      return row;
    });
  }, [charts.market_mode, markets]);

  return (
    <div className="flex flex-col gap-4">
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
            <Bar dataKey="lateRate" fill="#38bdf8" radius={[3, 3, 0, 0]}>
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
              dot={{ r: 3 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Profit by shipping mode">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={modeRows} margin={{ top: 16, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="shipping_mode" interval={0} angle={-20} textAnchor="end" height={56} tick={axisTick} />
            <YAxis tickFormatter={moneyTick} tick={{ fill: "#a1a1aa", fontSize: 12 }} width={48} />
            <Tooltip formatter={(value) => formatMoney(String(value ?? ""))} />
            <Bar dataKey="profitValue" fill="#34d399" radius={[3, 3, 0, 0]}>
              <LabelList
                dataKey="profitValue"
                position="top"
                formatter={(value) => labelText(value, (text) => moneyTick(Number(text)))}
              />
            </Bar>
          </BarChart>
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
              dot={{ r: 3 }}
            />
            <Line
              yAxisId="orders"
              type="monotone"
              dataKey="orders"
              name="Orders"
              stroke="#a78bfa"
              strokeWidth={2}
              dot={{ r: 3 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Monthly profit">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={monthRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="label" interval={2} tick={axisTick} />
            <YAxis tickFormatter={moneyTick} tick={{ fill: "#a1a1aa", fontSize: 12 }} width={48} />
            <Tooltip formatter={(value) => formatMoney(String(value ?? ""))} />
            <Line
              type="monotone"
              dataKey="profitValue"
              name="Profit"
              stroke="#34d399"
              strokeWidth={2}
              dot={{ r: 3 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Revenue by region" tall>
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
            <Bar dataKey="revenueValue" fill="#34d399" radius={[0, 3, 3, 0]}>
              <LabelList
                dataKey="revenueValue"
                position="right"
                formatter={(value) => labelText(value, (text) => moneyTick(Number(text)))}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Profit by region" tall>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={profitRegionRows}
            layout="vertical"
            margin={{ top: 8, right: 16, left: 8, bottom: 8 }}
          >
            <CartesianGrid stroke="#3f3f46" horizontal={false} />
            <XAxis type="number" tickFormatter={moneyTick} tick={{ fill: "#a1a1aa", fontSize: 12 }} />
            <YAxis type="category" dataKey="order_region" width={120} tick={axisTick} />
            <Tooltip formatter={(value) => formatMoney(String(value ?? ""))} />
            <Bar dataKey="profitValue" fill="#a78bfa" radius={[0, 3, 3, 0]}>
              <LabelList
                dataKey="profitValue"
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
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Profit by market and shipping mode">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={marketModeProfitRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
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
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
    </div>
  );
}

export function OrdersInteractiveCharts({ charts }: { charts: ChartResponse }) {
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
            <Bar dataKey="lateRate" fill="#38bdf8" radius={[3, 3, 0, 0]}>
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
            <Bar dataKey="scheduled" name="Scheduled days" fill="#38bdf8" radius={[3, 3, 0, 0]}>
              <LabelList dataKey="scheduled" position="top" />
            </Bar>
            <Bar dataKey="real" name="Real days" fill="#fbbf24" radius={[3, 3, 0, 0]}>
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
              dot={{ r: 3 }}
            />
          </LineChart>
        </ResponsiveContainer>
      </ChartFrame>
    </div>
  );
}
