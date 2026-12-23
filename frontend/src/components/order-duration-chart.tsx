"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

type DurationRow = {
  item: string;
  scheduled: number | null;
  real: number | null;
};

export function OrderDurationChart({ rows }: { rows: DurationRow[] }) {
  if (rows.length === 0) {
    return null;
  }
  return (
    <section className="rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <h2 className="text-sm font-medium">Scheduled vs real days</h2>
      <div className="mt-4 h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 16, right: 8, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#3f3f46" vertical={false} />
            <XAxis dataKey="item" tick={{ fill: "#a1a1aa", fontSize: 11 }} />
            <YAxis tick={{ fill: "#a1a1aa", fontSize: 12 }} width={32} />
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
      </div>
    </section>
  );
}
