import { Suspense } from "react";

import { AppNav } from "@/components/app-nav";
import { SnapshotStatus } from "@/components/snapshot-status";

export function AppHeader() {
  return (
    <header className="border-b border-zinc-200 dark:border-zinc-800">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-3 sm:px-6">
        <p className="text-sm font-semibold tracking-tight">SupplyChainIQ</p>
        <Suspense fallback={<p className="text-xs text-zinc-500">Loading snapshot…</p>}>
          <SnapshotStatus />
        </Suspense>
      </div>
      <div className="mx-auto w-full max-w-6xl px-2 sm:px-4">
        <Suspense fallback={<div className="h-10" />}>
          <AppNav />
        </Suspense>
      </div>
    </header>
  );
}
