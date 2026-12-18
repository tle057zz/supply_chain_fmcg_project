"use server";

import { revalidatePath } from "next/cache";

import { postDecision, postTask, recommendationErrorMessage } from "@/lib/recommendations";

export type DecisionFormState = {
  message: string | null;
};

function field(formData: FormData, name: string): string {
  return String(formData.get(name) ?? "").trim();
}

function recommendationId(formData: FormData): number | null {
  const parsed = Number(formData.get("recommendation_id"));
  if (!Number.isInteger(parsed) || parsed <= 0) {
    return null;
  }
  return parsed;
}

export async function submitDecision(
  _previous: DecisionFormState,
  formData: FormData,
): Promise<DecisionFormState> {
  const id = recommendationId(formData);
  const action = field(formData, "action");
  const reviewer = field(formData, "reviewer");
  const rationale = field(formData, "rationale");
  if (id === null) {
    return { message: "Recommendation is missing." };
  }
  if (action !== "approve" && action !== "reject") {
    return { message: "Choose approve or reject." };
  }
  if (!reviewer || !rationale) {
    return { message: "Reviewer and rationale are required." };
  }
  try {
    await postDecision(id, action, reviewer, rationale);
  } catch (error) {
    return { message: recommendationErrorMessage(error) };
  }
  revalidatePath("/decisions");
  return { message: null };
}

export async function submitTask(
  _previous: DecisionFormState,
  formData: FormData,
): Promise<DecisionFormState> {
  const id = recommendationId(formData);
  const owner = field(formData, "owner");
  const dueDate = field(formData, "due_date");
  const reviewer = field(formData, "reviewer");
  const rationale = field(formData, "rationale");
  if (id === null) {
    return { message: "Recommendation is missing." };
  }
  if (!owner || !dueDate || !reviewer || !rationale) {
    return { message: "Owner, due date, reviewer, and rationale are required." };
  }
  try {
    await postTask(id, owner, dueDate, reviewer, rationale);
  } catch (error) {
    return { message: recommendationErrorMessage(error) };
  }
  revalidatePath("/decisions");
  return { message: null };
}
