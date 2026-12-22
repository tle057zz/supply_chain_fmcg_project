"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, useTransition, type ReactNode } from "react";

import {
  injectNextBatch,
  injectUntilBatch,
  resetReplay,
} from "@/app/replay-actions";
import type { ReplayProgress, ReplayProgressStep } from "@/lib/replay-progress";

type ReplayControlsProps = {
  canInject: boolean;
  nextLabel: string | null;
  injected: number;
  total: number;
  status: ReactNode;
};

type BusyAction = "reset" | "next" | "until";

const INJECT_STEPS: ReplayProgressStep[] = [
  { name: "release", label: "Release batch", status: "pending" },
  { name: "bronze", label: "Load Bronze", status: "pending" },
  { name: "silver", label: "Build Silver", status: "pending" },
  { name: "gold", label: "Publish Gold", status: "pending" },
  { name: "reconcile:pipeline", label: "Reconcile pipeline", status: "pending" },
  { name: "reconcile:freshness", label: "Reconcile freshness", status: "pending" },
  { name: "anomaly", label: "Detect alerts", status: "pending" },
  { name: "recommendations", label: "Save recommendations", status: "pending" },
];

const RESET_STEPS: ReplayProgressStep[] = [
  { name: "warehouse", label: "Clear replay tables", status: "pending" },
  { name: "checkpoint", label: "Reset checkpoint", status: "pending" },
];

function isBusyAction(value: string | null): value is BusyAction {
  return value === "reset" || value === "next" || value === "until";
}

function stepStatusLabel(status: string): string {
  if (status === "running") {
    return "In progress";
  }
  if (status === "done" || status === "skipped") {
    return "Done";
  }
  if (status === "failed") {
    return "Failed";
  }
  return "Waiting";
}

function progressPercent(steps: ReplayProgressStep[]): number {
  if (steps.length === 0) {
    return 0;
  }
  const score = steps.reduce((total, step) => {
    if (step.status === "done" || step.status === "skipped") {
      return total + 1;
    }
    if (step.status === "running") {
      return total + 0.5;
    }
    return total;
  }, 0);
  return Math.min(100, (score / steps.length) * 100);
}

function untilBatchError(value: string, injected: number, total: number): string | null {
  const batchNumber = Number(value);
  if (!Number.isInteger(batchNumber)) {
    return "Enter a whole batch number.";
  }
  if (batchNumber <= injected) {
    return `Batch number must be higher than the number of injected batches (${injected}).`;
  }
  if (total > 0 && batchNumber > total) {
    return `Batch number cannot be higher than the total batches (${total}).`;
  }
  return null;
}

function StepBar({ status }: { status: string }) {
  const width =
    status === "done" || status === "skipped" || status === "failed"
      ? "100%"
      : status === "running"
        ? "55%"
        : "0%";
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

export function ReplayControls({
  canInject,
  nextLabel,
  injected,
  total,
  status,
}: ReplayControlsProps) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [confirmReset, setConfirmReset] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [busyAction, setBusyAction] = useState<BusyAction | null>(null);
  const [steps, setSteps] = useState<ReplayProgressStep[]>([]);
  const [untilValue, setUntilValue] = useState("");
  const [serverProgress, setServerProgress] = useState<ReplayProgress | null>(null);
  const [untilProgress, setUntilProgress] = useState<{
    current: number | null;
    target: number | null;
    completed: number;
    total: number;
  }>({ current: null, target: null, completed: 0, total: 0 });
  const hideTimer = useRef<number | null>(null);
  const sawRunning = useRef(false);

  const serverRunning = serverProgress?.status === "running";
  const displayAction: BusyAction | null =
    busyAction ??
    (serverRunning && isBusyAction(serverProgress?.action ?? null)
      ? serverProgress.action
      : null);
  const displaySteps =
    serverRunning && (serverProgress?.steps.length ?? 0) > 0
      ? serverProgress!.steps
      : steps;
  const controlsLocked = pending || serverRunning;

  function clearHideTimer() {
    if (hideTimer.current !== null) {
      window.clearTimeout(hideTimer.current);
      hideTimer.current = null;
    }
  }

  useEffect(() => {
    let cancelled = false;

    async function poll() {
      try {
        const response = await fetch("/api/replay/progress", { cache: "no-store" });
        if (!response.ok) {
          return;
        }
        const progress = (await response.json()) as ReplayProgress;
        if (cancelled) {
          return;
        }
        setServerProgress(progress);
        if (progress.status === "running" && progress.steps.length > 0) {
          sawRunning.current = true;
          setSteps(progress.steps);
          if (progress.action === "until") {
            setUntilProgress((current) => ({
              current: progress.release_seq,
              target: progress.target_seq ?? current.target,
              completed: progress.batches_completed,
              total: progress.batches_total || current.total,
            }));
          }
        } else if (
          sawRunning.current &&
          (progress.status === "ok" || progress.status === "failed")
        ) {
          sawRunning.current = false;
          router.refresh();
        }
        if (progress.status === "failed" && progress.error) {
          setMessage(progress.error);
        }
      } catch {
        return;
      }
    }

    void poll();
    const timer = window.setInterval(() => {
      void poll();
    }, 400);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      clearHideTimer();
    };
  }, [router]);

  function finishRun(resultMessage: string | null) {
    setConfirmReset(false);
    if (resultMessage) {
      setMessage(resultMessage);
      if (!serverRunning) {
        setBusyAction(null);
      }
      return;
    }
    setSteps((current) =>
      current.map((step) =>
        step.status === "failed" ? step : { ...step, status: "done" },
      ),
    );
    setUntilProgress((current) =>
      current.total > 0 ? { ...current, completed: current.total } : current,
    );
    router.refresh();
    clearHideTimer();
    hideTimer.current = window.setTimeout(() => {
      setBusyAction(null);
      setSteps([]);
      setUntilProgress({ current: null, target: null, completed: 0, total: 0 });
      hideTimer.current = null;
    }, 1200);
  }

  function run(action: "reset" | "next") {
    clearHideTimer();
    setMessage(null);
    setBusyAction(action);
    setSteps(action === "reset" ? RESET_STEPS : INJECT_STEPS);
    startTransition(async () => {
      const result = action === "reset" ? await resetReplay() : await injectNextBatch();
      finishRun(result.message);
    });
  }

  function runUntil() {
    const error = untilBatchError(untilValue, injected, total);
    if (error) {
      setMessage(error);
      return;
    }
    const batchNumber = Number(untilValue);
    clearHideTimer();
    setMessage(null);
    setBusyAction("until");
    setSteps(INJECT_STEPS);
    setUntilProgress({
      current: injected + 1,
      target: batchNumber,
      completed: 0,
      total: batchNumber - injected,
    });
    startTransition(async () => {
      const result = await injectUntilBatch(batchNumber);
      finishRun(result.message);
    });
  }

  const percent = progressPercent(displaySteps);
  const doneCount = displaySteps.filter(
    (step) => step.status === "done" || step.status === "skipped",
  ).length;
  const untilTotal =
    untilProgress.total ||
    (displayAction === "until" ? serverProgress?.batches_total ?? 0 : 0);
  const untilCompleted = Math.min(
    untilProgress.total > 0
      ? untilProgress.completed
      : (serverProgress?.batches_completed ?? 0),
    untilTotal,
  );
  const untilWaiting = Math.max(0, untilTotal - untilCompleted);
  const untilBatchPercent =
    untilTotal > 0 ? Math.min(100, (untilCompleted / untilTotal) * 100) : 0;
  const untilTarget = untilProgress.target ?? serverProgress?.target_seq ?? untilValue;
  const untilCurrent = untilProgress.current ?? serverProgress?.release_seq ?? null;
  const progressLabel =
    displayAction === "reset"
      ? "Resetting replay"
      : displayAction === "until"
        ? `Injecting until batch ${untilTarget}${
            untilCurrent ? ` · sequence ${untilCurrent}` : ""
          }`
        : "Injecting next batch";
  const showProgress = Boolean(displayAction && displaySteps.length > 0);

  return (
    <div className="flex w-full max-w-xl flex-col items-stretch gap-2">
      <div className="flex flex-wrap items-start justify-end gap-4">
        <div className="flex flex-col items-end gap-1 sm:items-start">
          <div className="flex flex-wrap items-center gap-2">
            {confirmReset ? (
              <>
                <button
                  type="button"
                  disabled={controlsLocked}
                  onClick={() => run("reset")}
                  className="rounded border border-foreground px-2 py-1 text-xs font-medium disabled:opacity-50"
                >
                  Confirm reset
                </button>
                <button
                  type="button"
                  disabled={controlsLocked}
                  onClick={() => setConfirmReset(false)}
                  className="rounded border border-zinc-300 px-2 py-1 text-xs text-zinc-600 disabled:opacity-50 dark:border-zinc-700 dark:text-zinc-400"
                >
                  Cancel
                </button>
              </>
            ) : (
              <button
                type="button"
                disabled={controlsLocked}
                onClick={() => {
                  setMessage(null);
                  setConfirmReset(true);
                }}
                className="rounded border border-zinc-300 px-2 py-1 text-xs disabled:opacity-50 dark:border-zinc-700"
              >
                Reset
              </button>
            )}
            <button
              type="button"
              disabled={controlsLocked || !canInject}
              onClick={() => run("next")}
              className="rounded border border-foreground px-2 py-1 text-xs font-medium disabled:opacity-50"
            >
              Inject next batch
            </button>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label className="sr-only" htmlFor="inject-until-batch">
              Inject until batch number
            </label>
            <input
              id="inject-until-batch"
              type="number"
              inputMode="numeric"
              min={injected + 1}
              max={total || undefined}
              step={1}
              value={untilValue}
              disabled={controlsLocked || !canInject}
              onChange={(event) => setUntilValue(event.target.value)}
              placeholder={`>${injected}`}
              className="w-16 rounded border border-zinc-300 bg-transparent px-2 py-1 text-xs disabled:opacity-50 dark:border-zinc-700"
            />
            <button
              type="button"
              disabled={controlsLocked || !canInject}
              onClick={runUntil}
              className="rounded border border-foreground px-2 py-1 text-xs font-medium disabled:opacity-50"
            >
              Inject until batch
            </button>
          </div>
          {!displayAction && nextLabel ? (
            <p className="max-w-56 text-xs text-zinc-500">{nextLabel}</p>
          ) : null}
          {message ? <p className="max-w-72 text-xs text-zinc-500">{message}</p> : null}
        </div>
        {status}
      </div>
      {showProgress ? (
        <div className="flex w-full flex-col gap-1">
          {displayAction === "until" && untilTotal > 0 ? (
            <>
              <div
                className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800"
                role="progressbar"
                aria-label="Batches waiting to be injected"
                aria-valuemin={0}
                aria-valuemax={untilTotal}
                aria-valuenow={untilCompleted}
              >
                <div
                  className="h-full bg-foreground"
                  style={{ width: `${untilBatchPercent}%` }}
                />
              </div>
              <p className="text-xs text-zinc-500">
                {untilWaiting} {untilWaiting === 1 ? "batch" : "batches"} waiting to be
                injected · {untilCompleted} of {untilTotal} injected
              </p>
            </>
          ) : null}
          <div
            className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800"
            role="progressbar"
            aria-label={displayAction === "reset" ? "Reset progress" : "Inject progress"}
            aria-valuemin={0}
            aria-valuemax={displaySteps.length}
            aria-valuenow={doneCount}
          >
            <div className="h-full bg-foreground" style={{ width: `${percent}%` }} />
          </div>
          <p className="text-xs text-zinc-500">
            {progressLabel} · {doneCount} of {displaySteps.length} done
          </p>
          <ol className="grid grid-cols-1 gap-x-4 gap-y-1 sm:grid-cols-2">
            {displaySteps.map((step) => (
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
      ) : null}
    </div>
  );
}
