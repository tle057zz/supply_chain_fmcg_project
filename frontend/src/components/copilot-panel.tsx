"use client";

import { useActionState } from "react";

import { submitCopilot, type CopilotFormState } from "@/app/decisions/copilot-action";

const initialState: CopilotFormState = { message: null, question: "", answer: null };

const fieldClass =
  "w-full rounded-md border border-zinc-300 bg-background px-3 py-2 text-sm text-foreground dark:border-zinc-700";

const buttonClass =
  "rounded-md border border-zinc-300 px-3 py-2 text-sm disabled:opacity-50 dark:border-zinc-700";

const examples = [
  "What are the published orders, revenue, profit, and late shipping rate?",
  "Why did late shipping increase?",
  "What if we lower the late rate?",
] as const;

function statusLabel(status: string): string {
  switch (status) {
    case "answered":
      return "Answered";
    case "evidence_only":
      return "Evidence only";
    case "withheld":
      return "Withheld";
    case "unsupported":
      return "Not available";
    default:
      return status;
  }
}

export function CopilotPanel() {
  const [state, formAction, pending] = useActionState(submitCopilot, initialState);
  const answer = state.answer;

  return (
    <section className="flex flex-col gap-4 rounded-lg border border-zinc-200 p-4 dark:border-zinc-800">
      <div>
        <h2 className="text-base font-medium">Ask the snapshot</h2>
        <p className="mt-2 max-w-xl text-sm leading-6 text-zinc-600 dark:text-zinc-400">
          Questions read published KPIs, shipping-mode slices, open-order risk, alerts, or
          recommendations. A number stays in the answer only when it matches that tool result.
        </p>
      </div>
      <form action={formAction} className="flex flex-col gap-3">
        <label htmlFor="copilot-question" className="flex flex-col gap-1 text-xs text-zinc-500">
          Question
          <textarea
            id="copilot-question"
            name="question"
            required
            rows={3}
            maxLength={500}
            defaultValue={state.question}
            className={fieldClass}
          />
        </label>
        {state.message ? (
          <p aria-live="polite" className="text-sm text-zinc-600 dark:text-zinc-400">
            {state.message}
          </p>
        ) : null}
        <button type="submit" disabled={pending} className={`${buttonClass} self-start`}>
          {pending ? "Asking…" : "Ask"}
        </button>
      </form>
      <div className="flex flex-wrap gap-2">
        {examples.map((question) => (
          <form key={question} action={formAction}>
            <input type="hidden" name="question" value={question} />
            <button type="submit" disabled={pending} className={buttonClass}>
              {question}
            </button>
          </form>
        ))}
      </div>
      {answer ? (
        <div className="flex flex-col gap-3 text-sm leading-6">
          <p className="text-xs uppercase tracking-wide text-zinc-500">
            {statusLabel(answer.answer_status)}
            {answer.tool ? ` · ${answer.tool}` : ""}
            {` · ${answer.validation.checked_numbers} numbers checked`}
          </p>
          <p>{answer.answer}</p>
          {answer.answer_status === "evidence_only" ? (
            <p className="text-zinc-500">
              The first draft was withheld because a number did not match the tool result.
            </p>
          ) : null}
          {answer.hypotheses.length > 0 ? (
            <ul className="flex flex-col gap-1">
              {answer.hypotheses.map((item) => (
                <li key={item.statement}>
                  <span className="text-xs uppercase tracking-wide text-zinc-500">Hypothesis</span>
                  {" · "}
                  {item.statement}
                </li>
              ))}
            </ul>
          ) : null}
          {answer.evidence.length > 0 ? (
            <ul className="flex flex-col gap-1 font-mono text-xs text-zinc-600 dark:text-zinc-400">
              {answer.evidence.map((item) => (
                <li key={`${item.path}-${item.scope}`}>
                  {item.scope} {item.metric} {item.value} · {item.grain} · {item.source}
                </li>
              ))}
            </ul>
          ) : null}
          {answer.score_model_version ? (
            <p className="text-xs text-zinc-500">Score model {answer.score_model_version}</p>
          ) : null}
          <p className="text-xs text-zinc-500">
            Template answer. This question does not change shipping, orders, prices, or a
            recommendation.
          </p>
        </div>
      ) : null}
    </section>
  );
}
