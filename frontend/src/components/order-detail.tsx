import Link from "next/link";

import { OrderDurationChart } from "@/components/order-duration-chart";
import { OrderRisk } from "@/components/risk-scores";
import { formatCount, formatMoney } from "@/lib/format";
import { kpiErrorMessage } from "@/lib/kpis";
import { ApiError } from "@/lib/api";
import { fetchOrder, type OrderItem, type ShippingOutcome } from "@/lib/orders";
import { fetchDeliveryRisk, riskErrorMessage, type DeliveryRiskResponse } from "@/lib/risk";

function textOrDash(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") {
    return "—";
  }
  return String(value);
}

function moneyOrDash(value: string | null): string {
  return value === null ? "—" : formatMoney(value);
}

function lateLabel(value: boolean | null): string {
  if (value === true) {
    return "Late";
  }
  if (value === false) {
    return "On time";
  }
  return "—";
}

function orderErrorMessage(error: unknown): string {
  if (error instanceof ApiError && error.detail) {
    return error.detail;
  }
  return kpiErrorMessage(error);
}

export async function OrderDetail({ params }: { params: Promise<{ orderId: string }> }) {
  const { orderId: rawId } = await params;
  if (!/^\d+$/.test(rawId)) {
    return <p className="text-sm text-zinc-500">Order not found.</p>;
  }

  let detail: Awaited<ReturnType<typeof fetchOrder>>;
  try {
    detail = await fetchOrder(Number(rawId));
  } catch (error) {
    return <p className="text-sm text-zinc-500">{orderErrorMessage(error)}</p>;
  }

  const order = detail.order;
  let risk: DeliveryRiskResponse | null = null;
  let riskMessage: string | null = null;
  try {
    risk = await fetchDeliveryRisk({ orderId: order.order_id, limit: 1 });
  } catch (error) {
    riskMessage = riskErrorMessage(error);
  }

  return (
    <div className="flex flex-col gap-8">
      <div>
        <Link href="/orders" className="text-sm text-zinc-500 hover:text-foreground">
          Orders
        </Link>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">Order {order.order_id}</h1>
        <p className="mt-2 text-sm text-zinc-500">
          {order.order_date} · {textOrDash(order.order_status)} · {textOrDash(order.market)} ·{" "}
          {textOrDash(order.shipping_mode)}
        </p>
      </div>
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div>
          <dt className="text-xs text-zinc-500">Region</dt>
          <dd>{textOrDash(order.order_region)}</dd>
        </div>
        <div>
          <dt className="text-xs text-zinc-500">Country</dt>
          <dd>{textOrDash(order.order_country)}</dd>
        </div>
        <div>
          <dt className="text-xs text-zinc-500">Units</dt>
          <dd className="tabular-nums">{formatCount(order.units)}</dd>
        </div>
        <div>
          <dt className="text-xs text-zinc-500">Revenue</dt>
          <dd className="tabular-nums">{formatMoney(order.revenue)}</dd>
        </div>
      </dl>
      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-medium">Line items</h2>
        <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
          <table className="min-w-full text-left text-sm">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="px-3 py-2 font-medium">Item</th>
                <th className="px-3 py-2 font-medium">Product</th>
                <th className="px-3 py-2 font-medium">Qty</th>
                <th className="px-3 py-2 font-medium">Total</th>
                <th className="px-3 py-2 font-medium">Profit</th>
                <th className="px-3 py-2 font-medium">Scheduled days</th>
              </tr>
            </thead>
            <tbody>
              {detail.items.map((item) => (
                <ItemRow key={item.order_item_id} item={item} />
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <OrderDurationChart
        rows={detail.outcomes.map((outcome) => ({
          item: String(outcome.order_item_id),
          scheduled: outcome.days_for_shipment_scheduled,
          real: outcome.days_for_shipping_real,
        }))}
      />
      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-medium">Shipping outcomes</h2>
        {detail.outcomes.length === 0 ? (
          <p className="text-sm text-zinc-500">No shipping outcome is in this snapshot yet.</p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-800">
            <table className="min-w-full text-left text-sm">
              <thead className="text-xs text-zinc-500">
                <tr>
                  <th className="px-3 py-2 font-medium">Item</th>
                  <th className="px-3 py-2 font-medium">Ship date</th>
                  <th className="px-3 py-2 font-medium">Scheduled days</th>
                  <th className="px-3 py-2 font-medium">Real days</th>
                  <th className="px-3 py-2 font-medium">Delivery status</th>
                  <th className="px-3 py-2 font-medium">Observed late</th>
                </tr>
              </thead>
              <tbody>
                {detail.outcomes.map((outcome) => (
                  <OutcomeRow key={outcome.order_item_id} outcome={outcome} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {riskMessage ? (
        <section className="rounded-lg border border-zinc-200 px-4 py-3 dark:border-zinc-800">
          <h2 className="text-sm font-medium">Risk</h2>
          <p className="mt-2 text-sm text-zinc-500">{riskMessage}</p>
        </section>
      ) : (
        <OrderRisk
          hasOutcome={detail.outcomes.length > 0}
          orderStatus={order.order_status}
          risk={risk}
        />
      )}
    </div>
  );
}

function ItemRow({ item }: { item: OrderItem }) {
  return (
    <tr className="border-t border-zinc-200 dark:border-zinc-800">
      <td className="px-3 py-2">{item.order_item_id}</td>
      <td className="px-3 py-2">{textOrDash(item.product_card_id)}</td>
      <td className="px-3 py-2 tabular-nums">{textOrDash(item.order_item_quantity)}</td>
      <td className="px-3 py-2 tabular-nums">{moneyOrDash(item.order_item_total)}</td>
      <td className="px-3 py-2 tabular-nums">{moneyOrDash(item.order_profit)}</td>
      <td className="px-3 py-2 tabular-nums">{textOrDash(item.days_for_shipment_scheduled)}</td>
    </tr>
  );
}

function OutcomeRow({ outcome }: { outcome: ShippingOutcome }) {
  return (
    <tr className="border-t border-zinc-200 dark:border-zinc-800">
      <td className="px-3 py-2">{outcome.order_item_id}</td>
      <td className="px-3 py-2 whitespace-nowrap">{textOrDash(outcome.shipping_date)}</td>
      <td className="px-3 py-2 tabular-nums">{textOrDash(outcome.days_for_shipment_scheduled)}</td>
      <td className="px-3 py-2 tabular-nums">{textOrDash(outcome.days_for_shipping_real)}</td>
      <td className="px-3 py-2">{textOrDash(outcome.delivery_status)}</td>
      <td className="px-3 py-2">{lateLabel(outcome.late_delivery_risk)}</td>
    </tr>
  );
}
