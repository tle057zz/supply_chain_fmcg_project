import Link from "next/link";

import { formatCount, formatSnapshot } from "@/lib/format";
import {
  OPERATIONS_PAGE_SIZE,
  fetchBatches,
  fetchReplay,
  fetchRuns,
  fetchViolations,
  operationsErrorMessage,
  operationsHref,
  type OperationsQuery,
  type PipelineRun,
  type PublishBatch,
  type PublishBatchList,
  type QualityViolation,
  type QualityViolationList,
  type ReplayStatus,
} from "@/lib/operations";

type Section<T> = {
  data: T | null;
  message: string | null;
};

function firstParam(value: string | string[] | undefined): string | undefined {
  const raw = Array.isArray(value) ? value[0] : value;
  const text = raw?.trim();
  return text ? text : undefined;
}

function offsetParam(value: string | string[] | undefined): number {
  const text = firstParam(value);
  const parsed = text ? Number(text) : 0;
  if (!Number.isInteger(parsed) || parsed < 0) {
    return 0;
  }
  return parsed;
}

function eventLabel(value: string): string {
  if (value === "order") {
    return "Order";
  }
  if (value === "shipping_outcome") {
    return "Shipping outcome";
  }
  return value;
}

function statusLabel(value: string): string {
  if (!value) {
    return "—";
  }
  return value.charAt(0).toUpperCase() + value.slice(1);
}

async function load<T>(fn: () => Promise<T>): Promise<Section<T>> {
  try {
    return { data: await fn(), message: null };
  } catch (error) {
    return { data: null, message: operationsErrorMessage(error) };
  }
}

function SectionMessage({ message }: { message: string }) {
  return <p className="text-sm text-zinc-500">{message}</p>;
}

function Pager({
  query,
  offset,
  total,
  field,
}: {
  query: OperationsQuery;
  offset: number;
  total: number;
  field: keyof OperationsQuery;
}) {
  const previous = Math.max(0, offset - OPERATIONS_PAGE_SIZE);
  const next = offset + OPERATIONS_PAGE_SIZE;
  return (
    <div className="flex gap-4 text-sm">
      {offset > 0 ? (
        <Link
          href={operationsHref({ ...query, [field]: previous })}
          className="text-zinc-500 hover:text-foreground"
        >
          Previous
        </Link>
      ) : (
        <span className="text-zinc-400">Previous</span>
      )}
      {next < total ? (
        <Link
          href={operationsHref({ ...query, [field]: next })}
          className="text-zinc-500 hover:text-foreground"
        >
          Next
        </Link>
      ) : (
        <span className="text-zinc-400">Next</span>
      )}
    </div>
  );
}

function ReplaySection({ replay }: { replay: Section<ReplayStatus> }) {
  if (replay.message || !replay.data) {
    return <SectionMessage message={replay.message ?? "Replay status is unavailable."} />;
  }
  const status = replay.data;
  if (status.status === "missing") {
    return <p className="text-sm text-zinc-500">Replay batches are not published in the warehouse.</p>;
  }
  const next = status.next_batch;
  return (
    <div className="flex flex-col gap-3">
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs text-zinc-500">Profile</dt>
          <dd>{status.profile ?? "—"}</dd>
        </div>
        <div>
          <dt className="text-xs text-zinc-500">Status</dt>
          <dd>{statusLabel(status.status)}</dd>
        </div>
        <div>
          <dt className="text-xs text-zinc-500">Released</dt>
          <dd>
            {formatCount(status.released_count)} of {formatCount(status.total_steps)}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-zinc-500">Watermark</dt>
          <dd className="font-mono text-xs">{status.watermark ?? "—"}</dd>
        </div>
      </dl>
      <p className="text-sm">
        Last release is sequence {formatCount(status.last_release_seq)}
        {status.last_batch_id ? `, ${status.last_batch_id}` : ""}.
      </p>
      {next ? (
        <p className="text-sm">
          Next release is sequence {formatCount(next.release_seq)}, {next.batch_id} (
          {eventLabel(next.event_type).toLowerCase()}, {formatCount(next.row_count)} rows
          {next.watermark_after ? `, watermark ${next.watermark_after}` : ""}).
        </p>
      ) : (
        <p className="text-sm">The release schedule is complete.</p>
      )}
      <p className="text-xs text-zinc-500">
        Use Inject next batch in the header to release the next batch. Reset clears the replay warehouse and returns this checkpoint to sequence 0.
        {status.updated_at ? ` Checkpoint updated ${formatSnapshot(status.updated_at)}.` : ""}
      </p>
    </div>
  );
}

function BatchTable({
  batches,
  query,
}: {
  batches: PublishBatchList;
  query: OperationsQuery;
}) {
  const pageEnd = Math.min(batches.offset + batches.batches.length, batches.total);
  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          ["Batches", batches.total],
          ["Received", batches.received_total],
          ["Accepted", batches.accepted_total],
          ["Quarantined", batches.quarantined_total],
        ].map(([label, value]) => (
          <article
            key={label}
            className="rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800"
          >
            <h3 className="text-xs text-zinc-500">{label}</h3>
            <p className="mt-2 text-2xl font-semibold tracking-tight tabular-nums">
              {formatCount(Number(value))}
            </p>
          </article>
        ))}
      </div>
      <p className="text-xs text-zinc-500">
        {batches.batches.length === 0
          ? batches.total === 0
            ? "No batches are published."
            : "No batches on this page."
          : `${formatCount(batches.offset + 1)}–${formatCount(pageEnd)} of ${formatCount(batches.total)}`}
      </p>
      <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
        <table className="min-w-full text-left text-sm">
          <thead className="text-xs text-zinc-500">
            <tr>
              <th className="px-3 py-2 font-medium">Seq</th>
              <th className="px-3 py-2 font-medium">Batch</th>
              <th className="px-3 py-2 font-medium">Type</th>
              <th className="px-3 py-2 font-medium">Received</th>
              <th className="px-3 py-2 font-medium">Accepted</th>
              <th className="px-3 py-2 font-medium">Quarantined</th>
              <th className="px-3 py-2 font-medium">Bronze</th>
            </tr>
          </thead>
          <tbody>
            {batches.batches.map((batch) => (
              <BatchRow key={batch.batch_id} batch={batch} />
            ))}
          </tbody>
        </table>
      </div>
      <Pager
        query={query}
        offset={batches.offset}
        total={batches.total}
        field="batchesOffset"
      />
    </div>
  );
}

function BatchRow({ batch }: { batch: PublishBatch }) {
  return (
    <tr className="border-t border-zinc-200 dark:border-zinc-800">
      <td className="px-3 py-2 tabular-nums">{batch.release_seq ?? "—"}</td>
      <td className="px-3 py-2 font-mono text-xs">{batch.batch_id}</td>
      <td className="px-3 py-2">{eventLabel(batch.event_type)}</td>
      <td className="px-3 py-2 tabular-nums">{formatCount(batch.received_count)}</td>
      <td className="px-3 py-2 tabular-nums">{formatCount(batch.accepted_count)}</td>
      <td className="px-3 py-2 tabular-nums">{formatCount(batch.quarantined_count)}</td>
      <td className="px-3 py-2">{batch.bronze_status ? statusLabel(batch.bronze_status) : "—"}</td>
    </tr>
  );
}

function RunTable({
  runs,
  query,
}: {
  runs: { total: number; offset: number; runs: PipelineRun[] };
  query: OperationsQuery;
}) {
  const pageEnd = Math.min(runs.offset + runs.runs.length, runs.total);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-zinc-500">
        {runs.runs.length === 0
          ? runs.total === 0
            ? "No pipeline runs are recorded."
            : "No runs on this page."
          : `${formatCount(runs.offset + 1)}–${formatCount(pageEnd)} of ${formatCount(runs.total)}`}
      </p>
      <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
        <table className="min-w-full text-left text-sm">
          <thead className="text-xs text-zinc-500">
            <tr>
              <th className="px-3 py-2 font-medium">When</th>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2 font-medium">Batch</th>
              <th className="px-3 py-2 font-medium">Accepted</th>
              <th className="px-3 py-2 font-medium">Quarantined</th>
            </tr>
          </thead>
          <tbody>
            {runs.runs.map((run) => (
              <RunRow key={`${run.at}-${run.batch_id ?? ""}`} run={run} />
            ))}
          </tbody>
        </table>
      </div>
      <Pager query={query} offset={runs.offset} total={runs.total} field="runsOffset" />
    </div>
  );
}

function RunRow({ run }: { run: PipelineRun }) {
  const stages = run.stages.map((stage) => `${stage.name} ${stage.status}`).join(" · ");
  return (
    <tr className="border-t border-zinc-200 align-top dark:border-zinc-800">
      <td className="px-3 py-2 font-mono text-xs">{formatSnapshot(run.at)}</td>
      <td className="px-3 py-2">
        {statusLabel(run.status)}
        {run.recovered ? " · recovered" : ""}
      </td>
      <td className="px-3 py-2">
        <p className="font-mono text-xs">{run.batch_id ?? "—"}</p>
        <p className="mt-1 text-xs text-zinc-500">
          {run.release_seq === null ? "No sequence" : `Sequence ${run.release_seq}`}
          {run.watermark ? ` · ${run.watermark}` : ""}
        </p>
        {stages ? <p className="mt-1 text-xs text-zinc-500">{stages}</p> : null}
        {run.error ? <p className="mt-1 text-xs text-zinc-500">{run.error}</p> : null}
      </td>
      <td className="px-3 py-2 tabular-nums">
        {run.accepted_count === null ? "—" : formatCount(run.accepted_count)}
      </td>
      <td className="px-3 py-2 tabular-nums">
        {run.quarantined_count === null ? "—" : formatCount(run.quarantined_count)}
      </td>
    </tr>
  );
}

function QuarantineTable({
  violations,
  query,
}: {
  violations: QualityViolationList;
  query: OperationsQuery;
}) {
  const pageEnd = Math.min(violations.offset + violations.violations.length, violations.total);
  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-zinc-500">
        {violations.violations.length === 0
          ? violations.total === 0
            ? "No quarantined rows."
            : "No quarantined rows on this page."
          : `${formatCount(violations.offset + 1)}–${formatCount(pageEnd)} of ${formatCount(violations.total)}`}
      </p>
      {violations.violations.length > 0 ? (
        <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
          <table className="min-w-full text-left text-sm">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="px-3 py-2 font-medium">When</th>
                <th className="px-3 py-2 font-medium">Batch</th>
                <th className="px-3 py-2 font-medium">Type</th>
                <th className="px-3 py-2 font-medium">Reasons</th>
                <th className="px-3 py-2 font-medium">Order item</th>
                <th className="px-3 py-2 font-medium">Order</th>
              </tr>
            </thead>
            <tbody>
              {violations.violations.map((row) => (
                <QuarantineRow key={row.quarantine_id} row={row} />
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <Pager
        query={query}
        offset={violations.offset}
        total={violations.total}
        field="quarantineOffset"
      />
    </div>
  );
}

function QuarantineRow({ row }: { row: QualityViolation }) {
  return (
    <tr className="border-t border-zinc-200 dark:border-zinc-800">
      <td className="px-3 py-2 font-mono text-xs">{formatSnapshot(row.quarantined_at)}</td>
      <td className="px-3 py-2 font-mono text-xs">{row.batch_id}</td>
      <td className="px-3 py-2">{eventLabel(row.event_type)}</td>
      <td className="px-3 py-2">{row.reason_codes.join(", ") || "—"}</td>
      <td className="px-3 py-2 font-mono text-xs">{row.order_item_id_raw ?? "—"}</td>
      <td className="px-3 py-2 font-mono text-xs">{row.order_id_raw ?? "—"}</td>
    </tr>
  );
}

export async function OperationsPanel({
  searchParams,
}: {
  searchParams: Promise<{
    batches_offset?: string | string[];
    runs_offset?: string | string[];
    quarantine_offset?: string | string[];
  }>;
}) {
  const params = await searchParams;
  const query: OperationsQuery = {
    batchesOffset: offsetParam(params.batches_offset),
    runsOffset: offsetParam(params.runs_offset),
    quarantineOffset: offsetParam(params.quarantine_offset),
  };
  const [replay, batches, runs, violations] = await Promise.all([
    load(fetchReplay),
    load(() => fetchBatches(query.batchesOffset)),
    load(() => fetchRuns(query.runsOffset)),
    load(() => fetchViolations(query.quarantineOffset)),
  ]);

  return (
    <div className="flex flex-col gap-10">
      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-medium">Replay</h2>
        <ReplaySection replay={replay} />
      </section>
      <section className="flex flex-col gap-3">
        <div>
          <h2 className="text-sm font-medium">Accepted and quarantined</h2>
          <p className="mt-1 text-xs text-zinc-500">
            Accepted rows are in Silver. Quarantined rows are the rejected records.
          </p>
        </div>
        {batches.message || !batches.data ? (
          <SectionMessage message={batches.message ?? "The batch ledger is unavailable."} />
        ) : (
          <BatchTable batches={batches.data} query={query} />
        )}
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-medium">Pipeline runs</h2>
        {runs.message || !runs.data ? (
          <SectionMessage message={runs.message ?? "Run history is unavailable."} />
        ) : (
          <RunTable runs={runs.data} query={query} />
        )}
      </section>
      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-medium">Quarantine</h2>
        {violations.message || !violations.data ? (
          <SectionMessage message={violations.message ?? "Quarantine is unavailable."} />
        ) : (
          <QuarantineTable violations={violations.data} query={query} />
        )}
      </section>
    </div>
  );
}
