import { describe, expect, it } from "vitest";

import {
  resolveHistoryPeriods,
  selectForecastSeries,
  getForecastAvailabilityMessage,
} from "../src/lib/forecast";

import type {
  ForecastSeriesOption,
} from "../src/lib/forecast";

const options: ForecastSeriesOption[] = [
  {
    series_id: 1,
    commodity: "bawang_merah",
    province: "Aceh",
    forecast_eligible: false,
  },
  {
    series_id: 2,
    commodity: "bawang_merah",
    province: "Bali",
    forecast_eligible: true,
  },
];

describe("Forecast series selection", () => {
  it("prefers an eligible series by default", () => {
    const selected = selectForecastSeries(
      options,
      undefined,
    );

    expect(selected?.series_id).toBe(2);
  });

  it("honors an explicitly selected unavailable series", () => {
    const selected = selectForecastSeries(options, "1");

    expect(selected?.series_id).toBe(1);
    expect(selected?.forecast_eligible).toBe(false);
  });

  it("rejects unknown series IDs", () => {
    expect(
      selectForecastSeries(options, "999"),
    ).toBeUndefined();
  });

  it("rejects malformed series IDs", () => {
    expect(
      selectForecastSeries(options, "abc"),
    ).toBeUndefined();

    expect(
      selectForecastSeries(options, ["1", "2"]),
    ).toBeUndefined();
  });

  it("handles an empty series catalogue", () => {
    expect(
      selectForecastSeries([], undefined),
    ).toBeUndefined();
  });
});

describe("History period selection", () => {
  it("accepts supported history periods", () => {
    expect(resolveHistoryPeriods("30")).toBe(30);
    expect(resolveHistoryPeriods("90")).toBe(90);
    expect(resolveHistoryPeriods("180")).toBe(180);
  });

  it("defaults to 90 periods for invalid values", () => {
    expect(resolveHistoryPeriods(undefined)).toBe(90);
    expect(resolveHistoryPeriods("1001")).toBe(90);
  });
});

describe("Forecast availability", () => {
  it("explains when no forecast has been published", () => {
    expect(
      getForecastAvailabilityMessage(null, null),
    ).toBe("No forecast run has been published yet.");
  });
});