"use client";

import {
  progressPercent,
  stepStatusLabel,
  type FilterProgressStep,
} from "@/lib/filter-progress";

function StepBar({ status }: { status: FilterProgressStep["status"] }) {
  const width =
    status === "done" || status === "failed" ? "100%" : status === "running" ? "55%" : "0%";
  return (
    <div className="h-1 w-14 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
      <div
        className={`h-full ${
          status === "failed"
            ? "bg-zinc-500"
            : status === "running"
              ? "animate-pulse bg-foreground"
              : "bg-foreground"
        }`}
        style={{ width }}
      />
    </div>
  );
}

export function FilterProgress({
  steps,
  label = "Applying filters",
}: {
  steps: FilterProgressStep[];
  label?: string;
}) {
  if (steps.length === 0) {
    return null;
  }
  const doneCount = steps.filter((step) => step.status === "done").length;
  const percent = progressPercent(steps);

  return (
    <div className="flex w-full max-w-xl flex-col gap-1">
      <div
        className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800"
        role="progressbar"
        aria-label="Filter progress"
        aria-valuemin={0}
        aria-valuemax={steps.length}
        aria-valuenow={doneCount}
      >
        <div className="h-full bg-foreground" style={{ width: `${percent}%` }} />
      </div>
      <p className="text-xs text-zinc-500">
        {label} · {doneCount} of {steps.length} done
      </p>
      <ol className="grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-2">
        {steps.map((step) => (
          <li
            key={step.name}
            className="flex items-center justify-between gap-2 text-[11px] text-zinc-500"
          >
            <span className={step.status === "running" ? "text-foreground" : undefined}>
              {step.label}
            </span>
            <span className="flex items-center gap-2">
              <StepBar status={step.status} />
              <span className="w-16 text-right">{stepStatusLabel(step.status)}</span>
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
