import { apiGet } from "@/lib/api";
import type { ReplayProgress } from "@/lib/replay-progress";

export async function GET() {
  try {
    const progress = await apiGet<ReplayProgress>("/api/v1/pipelines/replay/progress");
    return Response.json(progress);
  } catch {
    return Response.json(
      {
        action: null,
        status: "idle",
        batch_id: null,
        release_seq: null,
        current_step: null,
        done_count: 0,
        total_steps: 0,
        steps: [],
        error: null,
        updated_at: null,
        target_seq: null,
        batches_completed: 0,
        batches_total: 0,
      },
      { status: 503 },
    );
  }
}
