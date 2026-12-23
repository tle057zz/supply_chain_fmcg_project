"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";

import { orderListHref } from "@/lib/order-query";

type OrderFiltersProps = {
  markets: string[];
  shippingModes: string[];
  statuses: string[];
  regions: string[];
  market?: string;
  shippingMode?: string;
  orderStatus?: string;
  dateFrom?: string;
  dateTo?: string;
  orderRegion?: string;
};

const fieldClass =
  "min-w-36 rounded-md border border-zinc-300 bg-background px-3 py-2 text-sm text-foreground dark:border-zinc-700";

export function OrderFilters({
  markets,
  shippingModes,
  statuses,
  regions,
  market = "",
  shippingMode = "",
  orderStatus = "",
  dateFrom = "",
  dateTo = "",
  orderRegion = "",
}: OrderFiltersProps) {
  const router = useRouter();
  const filtered = Boolean(
    market || shippingMode || orderStatus || dateFrom || dateTo || orderRegion,
  );

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "").trim();
    router.push(
      orderListHref({
        market: text("market"),
        shippingMode: text("shipping_mode"),
        orderStatus: text("order_status"),
        dateFrom: text("date_from"),
        dateTo: text("date_to"),
        orderRegion: text("order_region"),
      }),
    );
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        Market
        <select name="market" defaultValue={market} className={fieldClass}>
          <option value="">All markets</option>
          {markets.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        Shipping mode
        <select name="shipping_mode" defaultValue={shippingMode} className={fieldClass}>
          <option value="">All modes</option>
          {shippingModes.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        Region
        <select name="order_region" defaultValue={orderRegion} className={fieldClass}>
          <option value="">All regions</option>
          {regions.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        Status
        <select name="order_status" defaultValue={orderStatus} className={fieldClass}>
          <option value="">All statuses</option>
          {statuses.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        From
        <input type="date" name="date_from" defaultValue={dateFrom} className={fieldClass} />
      </label>
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        To
        <input type="date" name="date_to" defaultValue={dateTo} className={fieldClass} />
      </label>
      <button
        type="submit"
        className="rounded-md border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700"
      >
        Apply
      </button>
      {filtered ? (
        <Link href="/orders" className="px-1 py-2 text-sm text-zinc-500 hover:text-foreground">
          Clear
        </Link>
      ) : null}
    </form>
  );
}
