import type { MarketPrice } from "./api/schemas";
import { formatCommodityName } from "./formatters";

// Filter and sort market records without mutating the original data.
export function filterMarketPrices(
  prices: MarketPrice[],
  filters: MarketFilters,
): MarketPrice[] {
  const query = filters.search.trim().toLowerCase();

  return prices
    .filter((item) => {
      const commodityName = formatCommodityName(
        item.commodity,
      ).toLowerCase();

      const matchesSearch =
        commodityName.includes(query) ||
        item.province.toLowerCase().includes(query);

      const matchesCommodity =
        filters.commodity === "all" ||
        item.commodity === filters.commodity;

      const matchesProvince =
        filters.province === "all" ||
        item.province === filters.province;

      const matchesAvailability =
        filters.availability === "all" ||
        (filters.availability === "available" &&
          item.forecast_eligible === true) ||
        (filters.availability === "unavailable" &&
          item.forecast_eligible === false) ||
        (filters.availability === "not_recorded" &&
          item.forecast_eligible === null);

      return (
        matchesSearch &&
        matchesCommodity &&
        matchesProvince &&
        matchesAvailability
      );
    })
    .sort((a, b) => comparePrices(a, b, filters.sort));
}

function comparePrices(
  a: MarketPrice,
  b: MarketPrice,
  sort: MarketSort,
): number {
  const byName =
    a.commodity.localeCompare(b.commodity, "id") ||
    a.province.localeCompare(b.province, "id");

  switch (sort) {
    case "price_high":
      return (
        compareNullable(
          a.last_observed_price,
          b.last_observed_price,
          "desc",
        ) || byName
      );

    case "price_low":
      return (
        compareNullable(
          a.last_observed_price,
          b.last_observed_price,
          "asc",
        ) || byName
      );

    case "change_high":
      return (
        compareNullable(
          a.price_change_pct,
          b.price_change_pct,
          "desc",
        ) || byName
      );

    case "change_low":
      return (
        compareNullable(
          a.price_change_pct,
          b.price_change_pct,
          "asc",
        ) || byName
      );

    default:
      return byName;
  }
}

// Missing values always appear after observed values.
function compareNullable(
  a: number | null,
  b: number | null,
  direction: "asc" | "desc",
): number {
  if (a === null && b === null) return 0;
  if (a === null) return 1;
  if (b === null) return -1;

  return direction === "asc" ? a - b : b - a;
}

export interface MarketFilters {
  search: string;
  commodity: string;
  province: string;
  availability: ForecastAvailabilityFilter;
  sort: MarketSort;
}

export type ForecastAvailabilityFilter =
  | "all"
  | "available"
  | "unavailable"
  | "not_recorded";

export type MarketSort =
  | "commodity"
  | "price_high"
  | "price_low"
  | "change_high"
  | "change_low";

export const DEFAULT_MARKET_FILTERS: MarketFilters = {
  search: "",
  commodity: "all",
  province: "all",
  availability: "all",
  sort: "commodity",
};