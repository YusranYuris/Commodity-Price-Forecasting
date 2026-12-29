// Shared formatting for prices, dates, and numeric values.
export function formatPrice(value: number | null): string {
  return value === null ? "—" : priceFormatter.format(value);
}

export function formatCount(value: number): string {
  return countFormatter.format(value);
}

export function formatPercent(
  value: number | null,
  signed = false,
): string {
  if (value === null) {
    return "—";
  }

  const rounded = Number(value.toFixed(2));
  const prefix = signed && rounded > 0 ? "+" : "";

  return `${prefix}${rounded.toFixed(2)}%`;
}

export function formatReportingDate(
  value: string | null,
  short = false,
): string {
  if (!value) {
    return "—";
  }

  const date = new Date(`${value}T00:00:00Z`);

  return short
    ? shortDateFormatter.format(date)
    : dateFormatter.format(date);
}

export function formatCommodityName(value: string): string {
  return value
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

const priceFormatter = new Intl.NumberFormat("id-ID", {
  style: "currency",
  currency: "IDR",
  minimumFractionDigits: 0,
  maximumFractionDigits: 0,
});

const countFormatter = new Intl.NumberFormat("en-US");

const dateFormatter = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  year: "numeric",
  timeZone: "UTC",
});

const shortDateFormatter = new Intl.DateTimeFormat("en-GB", {
  day: "numeric",
  month: "short",
  timeZone: "UTC",
});