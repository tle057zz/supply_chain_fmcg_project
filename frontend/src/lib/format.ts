const money = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const rate = new Intl.NumberFormat("en-US", {
  style: "percent",
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

const count = new Intl.NumberFormat("en-US");

const snapshot = new Intl.DateTimeFormat("en-US", {
  dateStyle: "medium",
  timeStyle: "medium",
  timeZone: "UTC",
});

function asNumber(value: string): number | null {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : null;
}

export function formatMoney(value: string): string {
  const parsed = asNumber(value);
  return parsed === null ? value : money.format(parsed);
}

export function formatRate(value: string): string {
  const parsed = asNumber(value);
  return parsed === null ? value : rate.format(parsed);
}

export function formatCount(value: number): string {
  return count.format(value);
}

export function formatSnapshot(value: string): string {
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    return value;
  }
  return `${snapshot.format(parsed)} UTC`;
}
