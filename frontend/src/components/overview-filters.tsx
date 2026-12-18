"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";

type OverviewFiltersProps = {
  markets: string[];
  shippingModes: string[];
  market?: string;
  shippingMode?: string;
};

export function OverviewFilters({
  markets,
  shippingModes,
  market = "",
  shippingMode = "",
}: OverviewFiltersProps) {
  const router = useRouter();
  const filtered = market !== "" || shippingMode !== "";

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const params = new URLSearchParams();
    const nextMarket = String(data.get("market") ?? "").trim();
    const nextMode = String(data.get("shipping_mode") ?? "").trim();
    if (nextMarket) {
      params.set("market", nextMarket);
    }
    if (nextMode) {
      params.set("shipping_mode", nextMode);
    }
    const query = params.toString();
    router.push(query ? `/?${query}` : "/");
  }

  return (
    <form onSubmit={onSubmit} className="flex flex-wrap items-end gap-3">
      <label className="flex flex-col gap-1 text-xs text-zinc-500">
        Market
        <select
          name="market"
          defaultValue={market}
          className="min-w-40 rounded-md border border-zinc-300 bg-background px-3 py-2 text-sm text-foreground dark:border-zinc-700"
        >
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
          className="min-w-44 rounded-md border border-zinc-300 bg-background px-3 py-2 text-sm text-foreground dark:border-zinc-700"
        >
          <option value="">All modes</option>
          {shippingModes.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </label>
      <button
        type="submit"
        className="rounded-md border border-zinc-300 px-3 py-2 text-sm dark:border-zinc-700"
      >
        Apply
      </button>
      {filtered ? (
        <Link href="/" className="px-1 py-2 text-sm text-zinc-500 hover:text-foreground">
          Clear
        </Link>
      ) : null}
    </form>
  );
}
