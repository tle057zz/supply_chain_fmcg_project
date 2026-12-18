import { Suspense } from "react";

import { OperationsPanel } from "@/components/operations-panel";

export const metadata = {
  title: "Data Operations",
};

export default function OperationsPage(props: PageProps<"/operations">) {
  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-8 px-4 py-8 sm:px-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Data Operations</h1>
        <p className="mt-2 max-w-xl text-sm leading-6 text-zinc-600 dark:text-zinc-400">
          Replay position, batch acceptance, pipeline runs, and quarantined rows.
        </p>
      </div>
      <Suspense fallback={<p className="text-sm text-zinc-500">Loading operations…</p>}>
        <OperationsPanel searchParams={props.searchParams} />
      </Suspense>
    </div>
  );
}
