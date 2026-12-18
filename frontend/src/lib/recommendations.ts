import "server-only";

import { ApiError, apiGet, apiPost } from "@/lib/api";
import type {
  RecommendationDetail,
  RecommendationList,
} from "@/lib/recommendation-types";

export function fetchRecommendations(): Promise<RecommendationList> {
  return apiGet<RecommendationList>("/api/v1/recommendations");
}

export function fetchRecommendation(recommendationId: number): Promise<RecommendationDetail> {
  return apiGet<RecommendationDetail>(`/api/v1/recommendations/${recommendationId}`);
}

export function postDecision(
  recommendationId: number,
  action: "approve" | "reject",
  reviewer: string,
  rationale: string,
): Promise<unknown> {
  return apiPost(`/api/v1/recommendations/${recommendationId}/decision`, {
    action,
    reviewer,
    rationale,
  });
}

export function postTask(
  recommendationId: number,
  owner: string,
  dueDate: string,
  reviewer: string,
  rationale: string,
): Promise<unknown> {
  return apiPost("/api/v1/tasks", {
    recommendation_id: recommendationId,
    owner,
    due_date: dueDate,
    reviewer,
    rationale,
  });
}

export function recommendationErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.detail) {
    return error.detail;
  }
  if (error instanceof ApiError && error.status === 404) {
    return "Recommendations are not published.";
  }
  if (error instanceof ApiError && error.status === 503) {
    return "Warehouse is unavailable.";
  }
  return "Recommendations are unavailable.";
}
