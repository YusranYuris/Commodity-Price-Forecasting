import { describe, expect, it } from "vitest";

import {
  forecastPointSchema,
  priceObservationSchema,
  seriesIdSchema,
  historyPeriodsSchema,
} from "../src/lib/api/schemas";

describe("API schema validation", () => {
  it("accepts a valid price observation", () => {
    const observation = {
      reporting_period: 784,
      reporting_date: "2026-12-24",
      price: 25000,
    };

    expect(
      priceObservationSchema.safeParse(observation).success,
    ).toBe(true);
  });

  it("accepts missing historical prices", () => {
    const observation = {
      reporting_period: 784,
      reporting_date: "2026-12-24",
      price: null,
    };

    expect(
      priceObservationSchema.safeParse(observation).success,
    ).toBe(true);
  });

  it("rejects prices provided as strings", () => {
    const observation = {
      reporting_period: 784,
      reporting_date: "2026-12-24",
      price: "25000",
    };

    expect(
      priceObservationSchema.safeParse(observation).success,
    ).toBe(false);
  });

  it("accepts forecasts without a known target date", () => {
    const forecast = {
      horizon: 1,
      target_reporting_period: 785,
      target_date: null,
      champion_price: 25000,
      challenger_price: 25100,
      actual_price: null,
    };

    expect(
      forecastPointSchema.safeParse(forecast).success,
    ).toBe(true);
  });

  it("rejects invalid series IDs", () => {
    expect(seriesIdSchema.safeParse(0).success).toBe(false);
    expect(seriesIdSchema.safeParse(-1).success).toBe(false);
  });

  it("rejects invalid history periods", () => {
    expect(historyPeriodsSchema.safeParse(0).success).toBe(false);
    expect(historyPeriodsSchema.safeParse(1001).success).toBe(false);
  });
});