import "server-only";

import { ApiError, apiPost } from "@/lib/api";
import type { CopilotAnswer } from "@/lib/copilot-types";

export function postCopilot(question: string): Promise<CopilotAnswer> {
  return apiPost<CopilotAnswer>("/api/v1/copilot/query", { question });
}

export function copilotErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.detail) {
    return error.detail;
  }
  if (error instanceof ApiError && error.status === 503) {
    return "Warehouse is unavailable.";
  }
  return "The copilot is unavailable.";
}
