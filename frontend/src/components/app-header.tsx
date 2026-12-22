import { Suspense } from "react";

import { AppNav } from "@/components/app-nav";
import { HeaderStatus } from "@/components/header-status";

export function AppHeader() {
  return (
    <header className="border-b border-zinc-200 dark:border-zinc-800">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-start justify-between gap-x-4 gap-y-2 px-4 py-3 sm:px-6">
        <p className="text-sm font-semibold tracking-tight">SupplyChainIQ</p>
        <Suspense fallback={<p className="text-xs text-zinc-500">Loading replay status…</p>}>
          <HeaderStatus />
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
