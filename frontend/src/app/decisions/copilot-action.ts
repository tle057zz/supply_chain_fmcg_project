"use server";

import { copilotErrorMessage, postCopilot } from "@/lib/copilot";
import type { CopilotAnswer } from "@/lib/copilot-types";

export type CopilotFormState = {
  message: string | null;
  question: string;
  answer: CopilotAnswer | null;
};

export async function submitCopilot(
  _previous: CopilotFormState,
  formData: FormData,
): Promise<CopilotFormState> {
  const question = String(formData.get("question") ?? "").trim();
  if (!question) {
    return { message: "Enter a question.", question: "", answer: null };
  }
  try {
    const answer = await postCopilot(question);
    return { message: null, question, answer };
  } catch (error) {
    return { message: copilotErrorMessage(error), question, answer: null };
  }
}
