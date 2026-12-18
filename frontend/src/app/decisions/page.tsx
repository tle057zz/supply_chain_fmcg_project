import { Suspense } from "react";

import { CopilotPanel } from "@/components/copilot-panel";
import { DecisionCenter } from "@/components/decision-center";

export const metadata = {
  title: "Decision Center",
};

export default function DecisionsPage() {
  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-8 px-4 py-8 sm:px-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Decision Center</h1>
        <p className="mt-2 max-w-xl text-sm leading-6 text-zinc-600 dark:text-zinc-400">
          Review a late-shipping recommendation, then approve, reject, or assign it. Ask a
          read-only question about the published snapshot.
        </p>
      </div>
      <CopilotPanel />
      <Suspense fallback={<p className="text-sm text-zinc-500">Loading recommendations…</p>}>
        <DecisionCenter />
      </Suspense>
    </div>
  );
}
