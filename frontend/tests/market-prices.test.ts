import { describe, expect, it } from "vitest";

import type { MarketPrice } from "../src/lib/api/schemas";
import { marketOverviewSchema } from "../src/lib/api/schemas";

import {
  DEFAULT_MARKET_FILTERS,
  filterMarketPrices,
} from "../src/lib/market-prices";

const firstPrice: MarketPrice = {
  series_id: 1,
  commodity: "bawang_merah",
  province: "Jawa Tengah",
  category: "bawang_merah",
  market_type: "pasar_tradisional",
  unit: "kg",
  latest_period_price: 20000,
  previous_period_price: 20000,
  last_observed_price: 20000,
  last_observed_date: "2026-12-24",
  price_change_pct: 0,
  forecast_eligible: true,
  forecast_reason: null,
};

const prices: MarketPrice[] = [
  firstPrice,
  {
    ...firstPrice,
    series_id: 2,
    commodity: "cabai_rawit_merah",
    province: "Jawa Timur",
    latest_period_price: null,
    last_observed_price: 40000,
    last_observed_date: "2026-12-23",
    price_change_pct: null,
    forecast_eligible: false,
    forecast_reason: "missing_actual_price",
  },
  {
    ...firstPrice,
    series_id: 3,
    province: "Maluku",
    latest_period_price: null,
    previous_period_price: null,
    last_observed_price: null,
    last_observed_date: null,
    price_change_pct: null,
    forecast_eligible: null,
    forecast_reason: null,
  },
];

describe("Market price filters", () => {
  it("searches human-readable commodity names", () => {
    const result = filterMarketPrices(prices, {
      ...DEFAULT_MARKET_FILTERS,
      search: "cabai rawit",
    });

    expect(result.map((item) => item.series_id)).toEqual([2]);
  });

  it("filters by province", () => {
    const result = filterMarketPrices(prices, {
      ...DEFAULT_MARKET_FILTERS,
      province: "Jawa Tengah",
    });

    expect(result.map((item) => item.series_id)).toEqual([1]);
  });

  it("distinguishes unavailable and unrecorded forecasts", () => {
    const result = filterMarketPrices(prices, {
      ...DEFAULT_MARKET_FILTERS,
      availability: "unavailable",
    });

    expect(result.map((item) => item.series_id)).toEqual([2]);
  });

  it("sorts missing prices after observed prices", () => {
    const result = filterMarketPrices(prices, {
      ...DEFAULT_MARKET_FILTERS,
      sort: "price_high",
    });

    expect(result.map((item) => item.series_id)).toEqual([
      2, 1, 3,
    ]);
  });

  it("does not mutate the original price records", () => {
    filterMarketPrices(prices, {
      ...DEFAULT_MARKET_FILTERS,
      sort: "price_high",
    });

    expect(prices.map((item) => item.series_id)).toEqual([
      1, 2, 3,
    ]);
  });
});

describe("Market overview schema", () => {
  it("accepts an overview without reporting data", () => {
    const result = marketOverviewSchema.safeParse({
      latest_reporting_date: null,
      previous_reporting_date: null,
      latest_run: null,
      recent_coverage: [],
      prices: [],
    });

    expect(result.success).toBe(true);
  });
});