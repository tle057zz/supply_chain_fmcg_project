import { Suspense } from "react";

import { OrdersPanel } from "@/components/orders-panel";

export const metadata = {
  title: "Order & Logistics",
};

export default function OrdersPage(props: PageProps<"/orders">) {
  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-8 px-4 py-8 sm:px-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Order & Logistics</h1>
        <p className="mt-2 max-w-xl text-sm leading-6 text-zinc-600 dark:text-zinc-400">
          Order activity and shipping performance for the published snapshot.
        </p>
      </div>
      <Suspense fallback={<p className="text-sm text-zinc-500">Loading orders…</p>}>
        <OrdersPanel searchParams={props.searchParams} />
      </Suspense>
    </div>
  );
}
