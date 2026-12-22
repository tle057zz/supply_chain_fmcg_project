import "server-only";

import { ApiError, apiGet } from "@/lib/api";

export const OPERATIONS_PAGE_SIZE = 20;

export type PublishBatch = {
  batch_id: string;
  event_type: string;
  release_seq: number | null;
  received_count: number;
  accepted_count: number;
  quarantined_count: number;
  bronze_status: string | null;
  published_at: string;
};

export type PublishBatchList = {
  total: number;
  received_total: number;
  accepted_total: number;
  quarantined_total: number;
  limit: number;
  offset: number;
  batches: PublishBatch[];
};

export type PipelineStage = {
  name: string;
  status: string;
  exit_code: number | null;
};

export type PipelineRun = {
  at: string;
  started_at: string | null;
  status: string;
  batch_id: string | null;
  release_seq: number | null;
  recovered: boolean;
  watermark: string | null;
  accepted_count: number | null;
  quarantined_count: number | null;
  snapshot_at: string | null;
  stages: PipelineStage[];
  error: string | null;
};

export type PipelineRunList = {
  total: number;
  limit: number;
  offset: number;
  runs: PipelineRun[];
};

export type ReplayNextBatch = {
  release_seq: number;
  batch_id: string;
  event_type: string;
  row_count: number;
  watermark_after: string | null;
};

export type ReplayStatus = {
  profile: string | null;
  status: string;
  last_release_seq: number;
  last_batch_id: string | null;
  watermark: string | null;
  total_steps: number;
  released_count: number;
  updated_at: string | null;
  next_batch: ReplayNextBatch | null;
};

export type ReplayControlResult = {
  action: string;
  status: string;
  replay: ReplayStatus;
  batch_id: string | null;
  release_seq: number | null;
  snapshot_at: string | null;
};

export type { ReplayProgress, ReplayProgressStep } from "@/lib/replay-progress";

export type QualityViolation = {
  quarantine_id: number;
  batch_id: string;
  event_type: string;
  reason_codes: string[];
  order_item_id_raw: string | null;
  order_id_raw: string | null;
  quarantined_at: string;
};

export type QualityViolationList = {
  total: number;
  limit: number;
  offset: number;
  violations: QualityViolation[];
};

export type OperationsQuery = {
  batchesOffset: number;
  runsOffset: number;
  quarantineOffset: number;
};

function pagePath(path: string, offset: number): string {
  const params = new URLSearchParams();
  params.set("limit", String(OPERATIONS_PAGE_SIZE));
  params.set("offset", String(offset));
  return `${path}?${params.toString()}`;
}

export function fetchBatches(offset: number): Promise<PublishBatchList> {
  return apiGet<PublishBatchList>(pagePath("/api/v1/pipelines/batches", offset));
}

export function fetchRuns(offset: number): Promise<PipelineRunList> {
  return apiGet<PipelineRunList>(pagePath("/api/v1/pipelines/runs", offset));
}

export function fetchReplay(): Promise<ReplayStatus> {
  return apiGet<ReplayStatus>("/api/v1/pipelines/replay");
}

export function fetchViolations(offset: number): Promise<QualityViolationList> {
  return apiGet<QualityViolationList>(pagePath("/api/v1/data-quality/violations", offset));
}

export function operationsHref(query: OperationsQuery): string {
  const params = new URLSearchParams();
  if (query.batchesOffset > 0) {
    params.set("batches_offset", String(query.batchesOffset));
  }
  if (query.runsOffset > 0) {
    params.set("runs_offset", String(query.runsOffset));
  }
  if (query.quarantineOffset > 0) {
    params.set("quarantine_offset", String(query.quarantineOffset));
  }
  const text = params.toString();
  return text ? `/operations?${text}` : "/operations";
}

export function operationsErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.status === 503) {
    return "Warehouse is unavailable.";
  }
  if (error instanceof ApiError && error.detail) {
    return error.detail;
  }
  return "This section is unavailable.";
}
