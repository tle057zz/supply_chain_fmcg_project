export type ReplayProgressStep = {
  name: string;
  label: string;
  status: string;
};

export type ReplayProgress = {
  action: string | null;
  status: string;
  batch_id: string | null;
  release_seq: number | null;
  current_step: string | null;
  done_count: number;
  total_steps: number;
  steps: ReplayProgressStep[];
  error: string | null;
  updated_at: string | null;
  target_seq: number | null;
  batches_completed: number;
  batches_total: number;
};
