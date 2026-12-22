"use server";

import { revalidatePath } from "next/cache";

import { ApiError, apiPost } from "@/lib/api";
import type { ReplayControlResult } from "@/lib/operations";

export type ReplayActionState = {
  message: string | null;
};

function replayErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.detail) {
    return error.detail;
  }
  if (error instanceof ApiError && error.status === 409) {
    return "A replay job is already running.";
  }
  if (error instanceof ApiError && error.status === 503) {
    return "Warehouse is unavailable.";
  }
  return "Replay control failed.";
}

async function runReplayAction(path: string): Promise<ReplayActionState> {
  try {
    await apiPost<ReplayControlResult>(path, {});
  } catch (error) {
    return { message: replayErrorMessage(error) };
  }
  revalidatePath("/", "layout");
  return { message: null };
}

export async function resetReplay(): Promise<ReplayActionState> {
  return runReplayAction("/api/v1/pipelines/replay/reset");
}

export async function injectNextBatch(): Promise<ReplayActionState> {
  return runReplayAction("/api/v1/pipelines/replay/next");
}

export async function injectUntilBatch(
  batchNumber: number,
): Promise<ReplayActionState> {
  try {
    await apiPost<ReplayControlResult>("/api/v1/pipelines/replay/until", {
      batch_number: batchNumber,
    });
  } catch (error) {
    return { message: replayErrorMessage(error) };
  }
  revalidatePath("/", "layout");
  return { message: null };
}
