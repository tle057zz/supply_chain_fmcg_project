import Link from "next/link";

import { formatCount } from "@/lib/format";
import { fetchRecommendations, recommendationErrorMessage } from "@/lib/recommendations";
import type { Recommendation } from "@/lib/recommendation-types";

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

function PendingCard({ recommendation }: { recommendation: Recommendation }) {
  return (
    <article className="rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-sm font-medium">{recommendation.title}</h3>
        <p className="text-xs uppercase tracking-wide text-zinc-500">Pending review</p>
      </div>
      <p className="mt-2 text-sm leading-6">{recommendation.summary}</p>
      <p className="mt-2 text-xs text-zinc-500">{scopeLabel(recommendation.scope)}</p>
      <p className="mt-2 text-sm">
        <Link
          href={`/alerts/${recommendation.alert_id}`}
          className="text-zinc-500 hover:text-foreground"
        >
          Incident report
        </Link>
      </p>
    </article>
  );
}

export async function PendingRecommendations() {
  let recommendations: Recommendation[] | null = null;
  let message: string | null = null;
  try {
    const queue = await fetchRecommendations();
    recommendations = queue.recommendations;
  } catch (error) {
    message = recommendationErrorMessage(error);
  }

  if (!recommendations) {
    return <p className="text-sm text-zinc-500">{message}</p>;
  }

  const pending = recommendations.filter((item) => item.status === "pending_review");

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-sm font-medium">Recommendations</h2>
        <p className="text-xs text-zinc-500">{formatCount(pending.length)} pending</p>
      </div>
      {pending.length === 0 ? (
        <p className="text-sm text-zinc-500">No recommendations are waiting for review.</p>
      ) : (
        <div className="flex flex-col gap-3">
          {pending.map((recommendation) => (
            <PendingCard key={recommendation.recommendation_id} recommendation={recommendation} />
          ))}
        </div>
      )}
      <p className="text-xs text-zinc-500">
        {formatCount(recommendations.length)} stored.{" "}
        <Link href="/decisions" className="hover:text-foreground">
          Review them in Decision Center.
        </Link>
      </p>
    </section>
  );
}
