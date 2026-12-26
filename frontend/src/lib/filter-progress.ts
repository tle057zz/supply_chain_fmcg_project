export type FilterStepStatus = "pending" | "running" | "done" | "failed";

export type FilterProgressStep = {
  name: string;
  label: string;
  status: FilterStepStatus;
};

export const OVERVIEW_APPLY_STEPS: FilterProgressStep[] = [
  { name: "filters", label: "Apply filters", status: "pending" },
  { name: "kpis", label: "Load KPIs", status: "pending" },
  { name: "charts", label: "Load charts", status: "pending" },
  { name: "overview", label: "Update overview", status: "pending" },
];

export const ORDERS_APPLY_STEPS: FilterProgressStep[] = [
  { name: "filters", label: "Apply filters", status: "pending" },
  { name: "orders", label: "Load orders", status: "pending" },
  { name: "charts", label: "Load charts", status: "pending" },
  { name: "risk", label: "Load risk scores", status: "pending" },
  { name: "page", label: "Update page", status: "pending" },
];

export function cloneSteps(steps: FilterProgressStep[]): FilterProgressStep[] {
  return steps.map((step) => ({ ...step, status: "pending" }));
}

export function markStep(
  steps: FilterProgressStep[],
  name: string,
  status: FilterStepStatus,
): FilterProgressStep[] {
  return steps.map((step) => (step.name === name ? { ...step, status } : step));
}

export function failRunningStep(steps: FilterProgressStep[]): FilterProgressStep[] {
  return steps.map((step) =>
    step.status === "running" ? { ...step, status: "failed" } : step,
  );
}

export function stepStatusLabel(status: FilterStepStatus): string {
  if (status === "running") {
    return "In progress";
  }
  if (status === "done") {
    return "Done";
  }
  if (status === "failed") {
    return "Failed";
  }
  return "Waiting";
}

export function progressPercent(steps: FilterProgressStep[]): number {
  if (steps.length === 0) {
    return 0;
  }
  const score = steps.reduce((total, step) => {
    if (step.status === "done") {
      return total + 1;
    }
    if (step.status === "running") {
      return total + 0.5;
    }
    return total;
  }, 0);
  return Math.min(100, (score / steps.length) * 100);
}
