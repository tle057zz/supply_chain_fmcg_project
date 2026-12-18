import { Suspense } from "react";

import { OrderDetail } from "@/components/order-detail";

export async function generateMetadata(props: PageProps<"/orders/[orderId]">) {
  const { orderId } = await props.params;
  return { title: /^\d+$/.test(orderId) ? `Order ${orderId}` : "Order" };
}

export default function OrderPage(props: PageProps<"/orders/[orderId]">) {
  return (
    <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 py-8 sm:px-6">
      <Suspense fallback={<p className="text-sm text-zinc-500">Loading order…</p>}>
        <OrderDetail params={props.params} />
      </Suspense>
    </div>
  );
}
