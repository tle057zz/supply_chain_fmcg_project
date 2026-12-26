"use client";

import type { FormEvent } from "react";

import type { FilterQuery } from "@/lib/dashboard-types";

type OverviewFiltersProps = {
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
  busy?: boolean;
  onApply: (query: FilterQuery) => void;
};

const fieldClass =
  "min-w-36 rounded-md border border-zinc-300 bg-background px-3 py-2 text-sm text-foreground dark:border-zinc-700";

export function overviewHref(query: FilterQuery): string {
  const params = new URLSearchParams();
  if (query.market) {
    params.set("market", query.market);
  }
  if (query.shippingMode) {
    params.set("shipping_mode", query.shippingMode);
  }
  if (query.orderRegion) {
    params.set("order_region", query.orderRegion);
  }
  if (query.orderStatus) {
    params.set("order_status", query.orderStatus);
  }
  if (query.dateFrom) {
    params.set("date_from", query.dateFrom);
  }
  if (query.dateTo) {
    params.set("date_to", query.dateTo);
  }
  const text = params.toString();
  return text ? `/?${text}` : "/";
}

export function OverviewFilters({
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
  busy = false,
  onApply,
}: OverviewFiltersProps) {
  const filtered = Boolean(
    market || shippingMode || orderStatus || dateFrom || dateTo || orderRegion,
  );

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "").trim();
    onApply({
      market: text("market") || undefined,
      shippingMode: text("shipping_mode") || undefined,
      orderStatus: text("order_status") || undefined,
      dateFrom: text("date_from") || undefined,
      dateTo: text("date_to") || undefined,
      orderRegion: text("order_region") || undefined,
    });
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        Market
        <select name="market" defaultValue={market} disabled={busy} className={fieldClass}>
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
        <select
          name="shipping_mode"
          defaultValue={shippingMode}
          disabled={busy}
          className={fieldClass}
        >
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
        <select
          name="order_region"
          defaultValue={orderRegion}
          disabled={busy}
          className={fieldClass}
        >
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
        <select
          name="order_status"
          defaultValue={orderStatus}
          disabled={busy}
          className={fieldClass}
        >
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
        <input
          type="date"
          name="date_from"
          defaultValue={dateFrom}
          disabled={busy}
          className={fieldClass}
        />
      </label>
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        To
        <input
          type="date"
          name="date_to"
          defaultValue={dateTo}
          disabled={busy}
          className={fieldClass}
        />
      </label>
      <button
        type="submit"
        disabled={busy}
        className="rounded-md border border-zinc-300 px-3 py-2 text-sm disabled:opacity-50 dark:border-zinc-700"
      >
        Apply
      </button>
      {filtered ? (
        <button
          type="button"
          disabled={busy}
          onClick={() => onApply({})}
          className="px-1 py-2 text-sm text-zinc-500 hover:text-foreground disabled:opacity-50"
        >
          Clear
        </button>
      ) : null}
    </form>
  );
}
