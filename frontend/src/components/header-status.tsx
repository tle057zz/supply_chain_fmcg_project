import { Suspense } from "react";

import { ReplayControls } from "@/components/replay-controls";
import { ApiError, apiGet } from "@/lib/api";
import { formatCount, formatSnapshot } from "@/lib/format";
import { fetchReplay, type ReplayStatus } from "@/lib/operations";

type HealthResponse = {
  status: string;
  database: string;
  snapshot_at: string | null;
};

type SnapshotView = {
  label: string;
  timestamp: string | null;
};

type ReplayView = {
  injected: number;
  total: number;
  left: number;
} | null;

function snapshotView(
  result: PromiseSettledResult<HealthResponse>,
): SnapshotView {
  if (result.status === "rejected") {
    const warehouseDown =
      result.reason instanceof ApiError && result.reason.status === 503;
    return {
      label: warehouseDown ? "Warehouse unavailable" : "Snapshot unavailable",
      timestamp: null,
    };
  }
  if (result.value.snapshot_at) {
    return {
      label: formatSnapshot(result.value.snapshot_at),
      timestamp: result.value.snapshot_at,
    };
  }
  return { label: "Snapshot not published", timestamp: null };
}

function replayView(
  result: PromiseSettledResult<ReplayStatus>,
): ReplayView {
  if (result.status === "rejected") {
    return null;
  }
  const status = result.value;
  if (status.status === "missing" || status.total_steps <= 0) {
    return null;
  }
  const injected = Math.max(0, status.released_count);
  const total = status.total_steps;
  return {
    injected,
    total,
    left: Math.max(0, total - injected),
  };
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-16">
      <dt className="text-[11px] uppercase tracking-wide text-zinc-500">{label}</dt>
      <dd className="font-mono text-sm text-foreground">{value}</dd>
    </div>
  );
}

async function HeaderSnapshot({ batches }: { batches: ReplayView }) {
  const health = await Promise.allSettled([apiGet<HealthResponse>("/health")]);
  const snapshot = snapshotView(health[0]);
  const progress =
    batches && batches.total > 0
      ? Math.min(100, (batches.injected / batches.total) * 100)
      : 0;

  return (
    <div className="flex flex-col items-end gap-1">
      {batches ? (
        <div className="flex flex-col items-end gap-1">
          <dl className="flex items-end gap-4">
            <Stat label="Injected" value={formatCount(batches.injected)} />
            <Stat label="Total" value={formatCount(batches.total)} />
            <Stat label="Left" value={formatCount(batches.left)} />
          </dl>
          <div
            className="h-1 w-full min-w-48 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800"
            role="progressbar"
            aria-label="Replay batches injected"
            aria-valuemin={0}
            aria-valuemax={batches.total}
            aria-valuenow={batches.injected}
          >
            <div
              className="h-full bg-foreground"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      ) : (
        <p className="text-xs text-zinc-500">Replay status unavailable</p>
      )}
      {snapshot.timestamp ? (
        <p className="text-xs text-zinc-500">
          Updated{" "}
          <time dateTime={snapshot.timestamp} className="font-mono text-foreground">
            {snapshot.label}
          </time>
        </p>
      ) : (
        <p className="text-xs text-zinc-500">{snapshot.label}</p>
      )}
    </div>
  );
}

export async function HeaderStatus() {
  const replay = await Promise.allSettled([fetchReplay()]);
  const batches = replayView(replay[0]);
  const replayStatus = replay[0].status === "fulfilled" ? replay[0].value : null;
  const next = replayStatus?.next_batch ?? null;
  const nextLabel = next
    ? `Next: sequence ${formatCount(next.release_seq)}, ${next.batch_id}`
    : replayStatus && replayStatus.status !== "missing"
      ? "Schedule complete"
      : null;

  return (
    <ReplayControls
      canInject={next !== null}
      nextLabel={nextLabel}
      injected={batches?.injected ?? 0}
      total={batches?.total ?? 0}
      status={
        <Suspense fallback={<p className="text-xs text-zinc-500">Loading snapshot…</p>}>
          <HeaderSnapshot batches={batches} />
        </Suspense>
      }
    />
  );
}
