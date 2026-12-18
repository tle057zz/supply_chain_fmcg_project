"use client";

import { useActionState } from "react";

import { submitDecision, submitTask, type DecisionFormState } from "@/app/decisions/actions";

const initialState: DecisionFormState = { message: null };

const fieldClass =
  "min-w-36 rounded-md border border-zinc-300 bg-background px-3 py-2 text-sm text-foreground dark:border-zinc-700";

const buttonClass =
  "rounded-md border border-zinc-300 px-3 py-2 text-sm disabled:opacity-50 dark:border-zinc-700";

function FormMessage({ message }: { message: string | null }) {
  if (!message) {
    return null;
  }
  return (
    <p aria-live="polite" className="text-sm text-zinc-600 dark:text-zinc-400">
      {message}
    </p>
  );
}

export function DecisionForms({ recommendationId }: { recommendationId: number }) {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <DecisionForm recommendationId={recommendationId} action="approve" label="Approve" />
      <DecisionForm recommendationId={recommendationId} action="reject" label="Reject" />
    </div>
  );
}

function DecisionForm({
  recommendationId,
  action,
  label,
}: {
  recommendationId: number;
  action: "approve" | "reject";
  label: string;
}) {
  const [state, formAction, pending] = useActionState(submitDecision, initialState);
  const reviewerId = `${action}-reviewer-${recommendationId}`;
  const rationaleId = `${action}-rationale-${recommendationId}`;

  return (
    <form action={formAction} className="flex flex-col gap-3">
      <input type="hidden" name="recommendation_id" value={recommendationId} />
      <input type="hidden" name="action" value={action} />
      <label htmlFor={reviewerId} className="flex flex-col gap-1 text-xs text-zinc-500">
        Reviewer
        <input id={reviewerId} name="reviewer" required className={fieldClass} />
      </label>
      <label htmlFor={rationaleId} className="flex flex-col gap-1 text-xs text-zinc-500">
        Rationale
        <textarea id={rationaleId} name="rationale" required rows={3} className={fieldClass} />
      </label>
      <FormMessage message={state.message} />
      <button type="submit" disabled={pending} className={buttonClass}>
        {pending ? "Saving…" : label}
      </button>
    </form>
  );
}

export function AssignForm({ recommendationId }: { recommendationId: number }) {
  const [state, formAction, pending] = useActionState(submitTask, initialState);
  const ownerId = `owner-${recommendationId}`;
  const dueId = `due-${recommendationId}`;
  const reviewerId = `assign-reviewer-${recommendationId}`;
  const rationaleId = `assign-rationale-${recommendationId}`;

  return (
    <form action={formAction} className="flex max-w-md flex-col gap-3">
      <input type="hidden" name="recommendation_id" value={recommendationId} />
      <label htmlFor={ownerId} className="flex flex-col gap-1 text-xs text-zinc-500">
        Owner
        <input id={ownerId} name="owner" required className={fieldClass} />
      </label>
      <label htmlFor={dueId} className="flex flex-col gap-1 text-xs text-zinc-500">
        Due date
        <input id={dueId} name="due_date" type="date" required className={fieldClass} />
      </label>
      <label htmlFor={reviewerId} className="flex flex-col gap-1 text-xs text-zinc-500">
        Reviewer
        <input id={reviewerId} name="reviewer" required className={fieldClass} />
      </label>
      <label htmlFor={rationaleId} className="flex flex-col gap-1 text-xs text-zinc-500">
        Rationale
        <textarea id={rationaleId} name="rationale" required rows={3} className={fieldClass} />
      </label>
      <FormMessage message={state.message} />
      <button type="submit" disabled={pending} className={buttonClass}>
        {pending ? "Saving…" : "Assign"}
      </button>
    </form>
  );
}
