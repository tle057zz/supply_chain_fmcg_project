"use client";

import type { ReactNode } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { formatMoney, formatRate } from "@/lib/format";

export type ChartSlice = {
  market: string;
  shippingMode: string;
  lateRate: number | null;
  revenue: number;
  profit: number;
};

const palette = ["#38bdf8", "#fbbf24", "#a78bfa", "#34d399", "#fb7185", "#f472b6"];

type ChartRow = Record<string, string | number | null>;

function rowsFor(slices: ChartSlice[], field: "lateRate" | "revenue" | "profit", markets: string[]) {
  const modes = [...new Set(slices.map((slice) => slice.shippingMode))];
  return modes.map((mode) => {
    const row: ChartRow = { mode };
    for (const market of markets) {
      const match = slices.find((slice) => slice.market === market && slice.shippingMode === mode);
      row[market] = match ? match[field] : null;
    }
    return row;
  });
}

function moneyTick(value: number): string {
  const absolute = Math.abs(value);
  if (absolute >= 1000) {
    return `$${Math.round(value / 1000)}k`;
  }
  return `$${Math.round(value)}`;
}

function ChartFrame({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <h2 className="text-sm font-medium">{title}</h2>
      <div className="mt-4 h-72">{children}</div>
    </section>
  );
}

const axisTick = { fill: "#a1a1aa", fontSize: 11 };

export function LateRateChart({ slices }: { slices: ChartSlice[] }) {
  if (slices.length === 0) {
    return (
      <p className="text-sm text-zinc-500">No market and shipping-mode slices match this filter.</p>
    );
  }
  const markets = [...new Set(slices.map((slice) => slice.market))];
  const rateRows = rowsFor(slices, "lateRate", markets);
  return (
    <ChartFrame title="Late shipping rate">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rateRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
          <CartesianGrid stroke="#3f3f46" vertical={false} />
          <XAxis
            dataKey="mode"
            interval={0}
            angle={-32}
            textAnchor="end"
            height={68}
            tick={axisTick}
          />
          <YAxis
            tickFormatter={(value: number) => formatRate(String(value))}
            tick={{ fill: "#a1a1aa", fontSize: 12 }}
            width={48}
            domain={[0, 1]}
          />
          <Tooltip formatter={(value) => formatRate(String(value ?? ""))} />
          <Legend />
          {markets.map((market, index) => (
            <Bar key={market} dataKey={market} fill={palette[index % palette.length]} radius={[3, 3, 0, 0]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

export function OverviewCharts({ slices }: { slices: ChartSlice[] }) {
  const markets = [...new Set(slices.map((slice) => slice.market))];
  const revenueRows = rowsFor(slices, "revenue", markets);
  const profitRows = rowsFor(slices, "profit", markets);

  if (slices.length === 0) {
    return (
      <p className="text-sm text-zinc-500">No market and shipping-mode slices match this filter.</p>
    );
  }

  return (
    <div className="grid gap-4">
      <LateRateChart slices={slices} />
      <ChartFrame title="Revenue">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={revenueRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis
              dataKey="mode"
              interval={0}
              angle={-32}
              textAnchor="end"
              height={68}
              tick={axisTick}
            />
            <YAxis tickFormatter={moneyTick} tick={{ fill: "#a1a1aa", fontSize: 12 }} width={48} />
            <Tooltip formatter={(value) => formatMoney(String(value ?? ""))} />
            <Legend />
            {markets.map((market, index) => (
              <Bar key={market} dataKey={market} fill={palette[index % palette.length]} radius={[3, 3, 0, 0]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
      <ChartFrame title="Profit">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={profitRows} margin={{ top: 8, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis
              dataKey="mode"
              interval={0}
              angle={-32}
              textAnchor="end"
              height={68}
              tick={axisTick}
            />
            <YAxis tickFormatter={moneyTick} tick={{ fill: "#a1a1aa", fontSize: 12 }} width={48} />
            <Tooltip formatter={(value) => formatMoney(String(value ?? ""))} />
            <Legend />
            {markets.map((market, index) => (
              <Bar key={market} dataKey={market} fill={palette[index % palette.length]} radius={[3, 3, 0, 0]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </ChartFrame>
    </div>
  );
}
