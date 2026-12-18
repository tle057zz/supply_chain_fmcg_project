import { Suspense } from "react";

import { OverviewPanel } from "@/components/overview-panel";

export const metadata = {
  title: {
    absolute: "Executive Overview · SupplyChainIQ",
  },
};

export default function Home(props: PageProps<"/">) {
  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-8 px-4 py-8 sm:px-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Executive Overview</h1>
        <p className="mt-2 max-w-xl text-sm leading-6 text-zinc-600 dark:text-zinc-400">
          Orders, revenue, profit, and late shipping for the published snapshot.
        </p>
      </div>
      <Suspense fallback={<p className="text-sm text-zinc-500">Loading overview…</p>}>
        <OverviewPanel searchParams={props.searchParams} />
      </Suspense>
    </div>
  );
}
