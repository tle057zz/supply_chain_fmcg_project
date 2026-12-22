import Link from "next/link";

import { AssignForm, DecisionForms } from "@/components/decision-forms";
import { formatCount, formatRate, formatSnapshot } from "@/lib/format";
import type {
  ActionTask,
  DecisionRecord,
  RecommendationDetail,
  RecommendationEvidence,
  RecommendationStatus,
} from "@/lib/recommendation-types";
import {
  fetchRecommendation,
  fetchRecommendations,
  recommendationErrorMessage,
} from "@/lib/recommendations";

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

function statusLabel(status: RecommendationStatus): string {
  switch (status) {
    case "pending_review":
      return "Pending review";
    case "approved":
      return "Approved";
    case "rejected":
      return "Rejected";
    case "assigned":
      return "Assigned";
  }
}

function EvidenceList({ evidence }: { evidence: RecommendationEvidence[] }) {
  return (
    <div className="flex flex-col gap-3">
      {evidence.map((item) => (
        <dl key={`${item.scope}-${item.batch_id}`} className="grid gap-2 text-sm sm:grid-cols-2">
          <div>
            <dt className="text-xs text-zinc-500">Scope</dt>
            <dd>{scopeLabel(item.scope)}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Metric</dt>
            <dd>{item.metric}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Observed rate</dt>
            <dd>{formatRate(item.observed_rate)}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Baseline rate</dt>
            <dd>{formatRate(item.baseline_rate)}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Observed outcomes</dt>
            <dd>
              {formatCount(item.observed_late_count)} late out of{" "}
              {formatCount(item.observed_outcome_count)}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Baseline outcomes</dt>
            <dd>
              {formatCount(item.baseline_late_count)} late out of{" "}
              {formatCount(item.baseline_outcome_count)}
            </dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Batch</dt>
            <dd className="break-all">{item.batch_id}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Rule</dt>
            <dd className="break-all">{item.threshold_rule}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Grain</dt>
            <dd>{item.grain}</dd>
          </div>
          <div>
            <dt className="text-xs text-zinc-500">Source</dt>
            <dd>{item.source}</dd>
          </div>
        </dl>
      ))}
    </div>
  );
}

function History({ decisions }: { decisions: DecisionRecord[] }) {
  return (
    <section className="flex flex-col gap-3">
      <h3 className="text-sm font-medium">Audit</h3>
      {decisions.length === 0 ? (
        <p className="text-sm text-zinc-500">No decisions yet.</p>
      ) : (
        <ol className="flex flex-col gap-3">
          {decisions.map((decision) => {
            const evidence = decision.evidence[0];
            return (
              <li key={decision.decision_id} className="text-sm leading-6">
                <p>
                  {decision.reviewer} · {statusLabel(decision.from_status)} →{" "}
                  {statusLabel(decision.to_status)}
                </p>
                <p>{decision.rationale}</p>
                {evidence ? (
                  <p className="text-zinc-500">
                    Stored rates {formatRate(evidence.observed_rate)} observed,{" "}
                    {formatRate(evidence.baseline_rate)} baseline.
                  </p>
                ) : null}
                <p className="font-mono text-xs text-zinc-500">
                  {formatSnapshot(decision.decided_at)}
                </p>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}

function TaskSummary({ task }: { task: ActionTask }) {
  return (
    <section className="flex flex-col gap-1 text-sm">
      <h3 className="text-sm font-medium">Assigned task</h3>
      <p>
        {task.owner} · due {task.due_date} · {task.status}
      </p>
      <p>{task.rationale}</p>
      <p className="text-xs text-zinc-500">Assigned by {task.reviewer}</p>
    </section>
  );
}

function RecommendationCard({ detail }: { detail: RecommendationDetail }) {
  const { recommendation, decisions, task } = detail;
  const status = recommendation.status;

  return (
    <article className="flex flex-col gap-6 rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-medium">{recommendation.title}</h2>
        <p className="text-xs uppercase tracking-wide text-zinc-500">{statusLabel(status)}</p>
      </div>
      <p className="text-sm leading-6">{recommendation.summary}</p>
      <p className="text-sm">
        <Link
          href={`/alerts/${recommendation.alert_id}`}
          className="text-zinc-500 hover:text-foreground"
        >
          Incident report
        </Link>
      </p>
      <section className="flex flex-col gap-3">
        <h3 className="text-sm font-medium">Evidence</h3>
        <EvidenceList evidence={recommendation.evidence} />
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium">Hypotheses</h3>
        <ul className="flex flex-col gap-1 text-sm">
          {recommendation.hypotheses.map((item) => (
            <li key={item.statement}>
              <span className="text-xs uppercase tracking-wide text-zinc-500">Hypothesis</span>
              {" · "}
              {item.statement}
            </li>
          ))}
        </ul>
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium">Recommended actions</h3>
        <ul className="list-disc pl-5 text-sm leading-6">
          {recommendation.recommended_actions.map((action) => (
            <li key={action}>{action}</li>
          ))}
        </ul>
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-medium">Assumptions</h3>
        <ul className="list-disc pl-5 text-sm leading-6">
          {recommendation.assumptions.map((assumption) => (
            <li key={assumption}>{assumption}</li>
          ))}
        </ul>
      </section>
      {status === "pending_review" ? (
        <DecisionForms recommendationId={recommendation.recommendation_id} />
      ) : null}
      {status === "approved" ? (
        <AssignForm recommendationId={recommendation.recommendation_id} />
      ) : null}
      {status === "rejected" ? (
        <p className="text-sm text-zinc-500">A rejected recommendation cannot be assigned.</p>
      ) : null}
      {task ? <TaskSummary task={task} /> : null}
      <History decisions={decisions} />
    </article>
  );
}

export async function DecisionCenter() {
  let details: RecommendationDetail[] | null = null;
  let message: string | null = null;
  try {
    const queue = await fetchRecommendations();
    details = await Promise.all(
      queue.recommendations.map((item) => fetchRecommendation(item.recommendation_id)),
    );
  } catch (error) {
    message = recommendationErrorMessage(error);
  }

  if (!details) {
    return <p className="text-sm text-zinc-500">{message}</p>;
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="text-xs text-zinc-500">
        {formatCount(details.length)} stored. A later batch keeps this queue. A decision
        does not change shipping, orders, or prices.
      </p>
      {details.length === 0 ? (
        <p className="text-sm text-zinc-500">
          No recommendations are stored. One is saved when a late-shipping alert is stored.
        </p>
      ) : (
        details.map((detail) => (
          <RecommendationCard key={detail.recommendation.recommendation_id} detail={detail} />
        ))
      )}
    </div>
  );
}
