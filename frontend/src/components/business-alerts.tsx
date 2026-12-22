import Link from "next/link";

import { formatCount, formatRate, formatSnapshot } from "@/lib/format";
import type { BusinessAlert, BusinessAlertList } from "@/lib/alerts";

function scopeLabel(scope: string): string {
  if (scope === "overall") {
    return "Overall late shipping rate";
  }
  const prefix = "shipping_mode:";
  if (scope.startsWith(prefix)) {
    return `${scope.slice(prefix.length)} late shipping rate`;
  }
  return scope;
}

function AlertCard({ alert }: { alert: BusinessAlert }) {
  return (
    <article className="rounded-lg border border-zinc-900 px-4 py-3 dark:border-zinc-200">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium">{scopeLabel(alert.scope)}</h3>
        <p className="text-xs uppercase tracking-wide text-zinc-500">{alert.severity}</p>
      </div>
      <p className="mt-2 text-sm leading-6">
        {formatRate(alert.observed_rate)} in {alert.batch_id}
        {" "}({formatCount(alert.observed_late_count)} late out of{" "}
        {formatCount(alert.observed_outcome_count)}). Earlier outcome batches were{" "}
        {formatRate(alert.baseline_rate)} ({formatCount(alert.baseline_late_count)} late out of{" "}
        {formatCount(alert.baseline_outcome_count)}).
      </p>
      <p className="mt-1 font-mono text-xs text-zinc-500">
        Detected {formatSnapshot(alert.detected_at)}
      </p>
      <p className="mt-2 text-sm">
        <Link href={`/alerts/${alert.alert_id}`} className="text-zinc-500 hover:text-foreground">
          Incident report
        </Link>
      </p>
    </article>
  );
}

export function BusinessAlerts({ alerts }: { alerts: BusinessAlertList }) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">Alerts</h2>
        <p className="text-xs text-zinc-500">
          {formatCount(alerts.total)} stored
        </p>
      </div>
      {alerts.alerts.length === 0 ? (
        <p className="text-sm text-zinc-500">No late-shipping alerts are stored.</p>
      ) : (
        <div className="flex flex-col gap-3">
          {alerts.alerts.map((alert) => (
            <AlertCard key={alert.alert_id} alert={alert} />
          ))}
        </div>
      )}
      <p className="text-xs text-zinc-500">
        A stored alert stays on this page after later batches. Those late rows stay in the published totals.
      </p>
    </section>
  );
}
