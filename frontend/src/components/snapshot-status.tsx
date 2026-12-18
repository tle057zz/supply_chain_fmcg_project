import { ApiError, apiGet } from "@/lib/api";
import { formatSnapshot } from "@/lib/format";

type HealthResponse = {
  status: string;
  database: string;
  snapshot_at: string | null;
};

export async function SnapshotStatus() {
  let label = "Snapshot unavailable";
  let timestamp: string | null = null;

  try {
    const health = await apiGet<HealthResponse>("/health");
    if (health.snapshot_at) {
      timestamp = health.snapshot_at;
      label = formatSnapshot(health.snapshot_at);
    } else {
      label = "Snapshot not published";
    }
  } catch (error) {
    const warehouseDown = error instanceof ApiError && error.status === 503;
    label = warehouseDown ? "Warehouse unavailable" : "Snapshot unavailable";
  }

  if (!timestamp) {
    return <p className="text-xs text-zinc-500">{label}</p>;
  }

  return (
    <p className="text-xs text-zinc-500">
      Updated{" "}
      <time dateTime={timestamp} className="font-mono text-foreground">
        {label}
      </time>
    </p>
  );
}
