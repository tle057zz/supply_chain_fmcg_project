import Link from "next/link";

import { formatCount, formatMoney, formatRate } from "@/lib/format";
import type { DeliveryRiskPrediction, DeliveryRiskResponse } from "@/lib/risk";

function scopePhrase(row: DeliveryRiskPrediction): string {
  if (row.baseline_scope === "market_mode") {
    return [row.market, row.shipping_mode].filter(Boolean).join(" · ");
  }
  return row.shipping_mode;
}

function baselineSentence(row: DeliveryRiskPrediction): string {
  return `Baseline is the ${scopePhrase(row)} late rate, ${formatCount(row.baseline_late_count)} late out of ${formatCount(row.baseline_outcome_count)} outcomes.`;
}

function thresholdSentence(row: DeliveryRiskPrediction, thresholdRate: string): string {
  const rate = formatRate(thresholdRate);
  if (row.above_threshold) {
    return `Above the snapshot late rate of ${rate}.`;
  }
  return `At or below the snapshot late rate of ${rate}.`;
}

export function RiskList({
  risk,
  filtered,
}: {
  risk: DeliveryRiskResponse;
  filtered: boolean;
}) {
  const shown = risk.predictions.length;
  const scopeNote = filtered ? " in this filter" : "";

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">Risk</h2>
        <p className="text-xs text-zinc-500">
          {formatCount(risk.total)} open {risk.total === 1 ? "order" : "orders"}
          {scopeNote}. {formatCount(risk.above_threshold_total)} above the snapshot late rate of{" "}
          {formatRate(risk.threshold_rate)}.
        </p>
      </div>
      <p className="text-sm text-zinc-500">
        The score is the published late rate for the order&apos;s market and shipping mode when that
        slice has at least {formatCount(risk.min_sample_size)} outcomes. Otherwise it is the rate
        for the shipping mode. Scores cover orders still waiting on a shipping outcome.
        Canceled orders are left out.
      </p>
      {shown === 0 ? (
        <p className="text-sm text-zinc-500">No open orders have a published risk score for this filter.</p>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
          <table className="min-w-full text-left text-sm">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="px-3 py-2 font-medium">Order</th>
                <th className="px-3 py-2 font-medium">Market</th>
                <th className="px-3 py-2 font-medium">Mode</th>
                <th className="px-3 py-2 font-medium">Revenue</th>
                <th className="px-3 py-2 font-medium">Score</th>
                <th className="px-3 py-2 font-medium">Baseline</th>
                <th className="px-3 py-2 font-medium">Versus snapshot</th>
              </tr>
            </thead>
            <tbody>
              {risk.predictions.map((row) => (
                <tr key={row.order_id} className="border-t border-zinc-200 dark:border-zinc-800">
                  <td className="px-3 py-2">
                    <Link href={`/orders/${row.order_id}`} className="font-medium hover:underline">
                      {row.order_id}
                    </Link>
                  </td>
                  <td className="px-3 py-2">{row.market ?? "—"}</td>
                  <td className="px-3 py-2 whitespace-nowrap">{row.shipping_mode}</td>
                  <td className="px-3 py-2 whitespace-nowrap tabular-nums">{formatMoney(row.revenue)}</td>
                  <td className="px-3 py-2 tabular-nums" title={row.risk_score}>
                    {formatRate(row.risk_score)}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap tabular-nums">
                    {formatCount(row.baseline_late_count)}/{formatCount(row.baseline_outcome_count)}
                  </td>
                  <td className="px-3 py-2 whitespace-nowrap">
                    {row.above_threshold ? "Above" : "At or below"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {shown > 0 ? (
        <p className="text-xs text-zinc-500">
          Highest {formatCount(shown)} of {formatCount(risk.total)} by score, then revenue.
        </p>
      ) : null}
    </section>
  );
}

export function OrderRisk({
  hasOutcome,
  orderStatus,
  risk,
}: {
  hasOutcome: boolean;
  orderStatus: string | null;
  risk: DeliveryRiskResponse | null;
}) {
  const row = risk?.predictions[0];

  return (
    <section className="rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800">
      <h2 className="text-sm font-medium">Risk</h2>
      {row && risk ? (
        <div className="mt-2 flex flex-col gap-1 text-sm">
          <p className="text-lg font-semibold tabular-nums" title={row.risk_score}>
            {formatRate(row.risk_score)}
          </p>
          <p className="text-zinc-500">{baselineSentence(row)}</p>
          <p className="text-zinc-500">{thresholdSentence(row, risk.threshold_rate)}</p>
        </div>
      ) : hasOutcome ? (
        <p className="mt-2 text-sm text-zinc-500">
          A shipping outcome is in this snapshot. Risk scores cover orders that are still waiting on
          an outcome.
        </p>
      ) : orderStatus === "CANCELED" ? (
        <p className="mt-2 text-sm text-zinc-500">
          Canceled orders are left out of late-shipping risk scores.
        </p>
      ) : (
        <p className="mt-2 text-sm text-zinc-500">
          No shipping-mode baseline is published for this order.
        </p>
      )}
    </section>
  );
}
