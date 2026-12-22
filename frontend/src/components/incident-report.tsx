import Link from "next/link";

import { formatCount, formatRate, formatSnapshot } from "@/lib/format";
import { fetchIncident, incidentErrorMessage, type IncidentEvidence } from "@/lib/incidents";

function scopeLabel(scope: string): string {
  if (scope === "overall") {
    return "Overall";
  }
  const prefix = "shipping_mode:";
  if (scope.startsWith(prefix)) {
    return scope.slice(prefix.length);
  }
  return scope;
}

function Evidence({ evidence }: { evidence: IncidentEvidence }) {
  return (
    <dl className="grid gap-3 text-sm sm:grid-cols-2">
      <div>
        <dt className="text-xs text-zinc-500">Scope</dt>
        <dd>{scopeLabel(evidence.scope)}</dd>
      </div>
      <div>
        <dt className="text-xs text-zinc-500">Metric</dt>
        <dd>{evidence.metric}</dd>
      </div>
      <div>
        <dt className="text-xs text-zinc-500">Observed rate</dt>
        <dd className="tabular-nums">{formatRate(evidence.observed_rate)}</dd>
      </div>
      <div>
        <dt className="text-xs text-zinc-500">Baseline rate</dt>
        <dd className="tabular-nums">{formatRate(evidence.baseline_rate)}</dd>
      </div>
      <div>
        <dt className="text-xs text-zinc-500">Observed outcomes</dt>
        <dd className="tabular-nums">
          {formatCount(evidence.observed_late_count)} late of{" "}
          {formatCount(evidence.observed_outcome_count)}
        </dd>
      </div>
      <div>
        <dt className="text-xs text-zinc-500">Baseline outcomes</dt>
        <dd className="tabular-nums">
          {formatCount(evidence.baseline_late_count)} late of{" "}
          {formatCount(evidence.baseline_outcome_count)}
        </dd>
      </div>
      <div>
        <dt className="text-xs text-zinc-500">Batch</dt>
        <dd className="font-mono text-xs">{evidence.batch_id}</dd>
      </div>
      <div>
        <dt className="text-xs text-zinc-500">Rule</dt>
        <dd className="font-mono text-xs">{evidence.threshold_rule}</dd>
      </div>
    </dl>
  );
}

export async function IncidentReport({ params }: { params: Promise<{ alertId: string }> }) {
  const { alertId } = await params;
  if (!/^\d+$/.test(alertId)) {
    return <p className="text-sm text-zinc-500">Alert not found.</p>;
  }

  let report: Awaited<ReturnType<typeof fetchIncident>>;
  try {
    report = await fetchIncident(Number(alertId));
  } catch (error) {
    return <p className="text-sm text-zinc-500">{incidentErrorMessage(error)}</p>;
  }

  return (
    <div className="flex flex-col gap-8">
      <div>
        <Link href="/" className="text-sm text-zinc-500 hover:text-foreground">
          Executive Overview
        </Link>
        <div className="mt-2 flex flex-wrap items-baseline justify-between gap-2">
          <h1 className="text-2xl font-semibold tracking-tight">{report.title}</h1>
          <p className="text-xs uppercase tracking-wide text-zinc-500">{report.severity}</p>
        </div>
        <p className="mt-2 max-w-3xl text-sm leading-6">{report.summary}</p>
        <p className="mt-2 font-mono text-xs text-zinc-500">
          Detected {formatSnapshot(report.detected_at)} · alert {report.alert_id}
        </p>
      </div>
      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-medium">Evidence</h2>
        <Evidence evidence={report.evidence} />
      </section>
      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-medium">Hypotheses</h2>
        <ul className="flex flex-col gap-1 text-sm">
          {report.hypotheses.map((item) => (
            <li key={item.statement}>
              <span className="text-xs uppercase tracking-wide text-zinc-500">Hypothesis</span>
              {" · "}
              {item.statement}
            </li>
          ))}
        </ul>
      </section>
      <section className="flex flex-col gap-2">
        <h2 className="text-sm font-medium">Assumptions</h2>
        <ul className="list-disc pl-5 text-sm leading-6">
          {report.assumptions.map((assumption) => (
            <li key={assumption}>{assumption}</li>
          ))}
        </ul>
      </section>
      <p className="text-sm">
        <Link href="/decisions" className="text-zinc-500 hover:text-foreground">
          Decision Center
        </Link>
      </p>
    </div>
  );
}
