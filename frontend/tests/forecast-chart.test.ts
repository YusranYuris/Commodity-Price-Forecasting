import { describe, expect, it } from "vitest";

import { buildForecastChartData } from "../src/lib/forecast-chart";

const observations = [
  {
    reporting_period: 783,
    reporting_date: "2026-12-23",
    price: 36000,
  },
  {
    reporting_period: 784,
    reporting_date: "2026-12-24",
    price: 36150,
  },
];

const points = [
  {
    horizon: 1,
    target_reporting_period: 785,
    target_date: null,
    champion_price: 36150,
    challenger_price: 36179,
    actual_price: null,
  },
];

const origin = {
  period: 784,
  date: "2026-12-24",
  price: 36150,
};

describe("buildForecastChartData", () => {
  it("combines history and forecast periods", () => {
    const result = buildForecastChartData(
      observations,
      points,
      origin,
    );

    expect(result.map((row) => row.period)).toEqual([
      783, 784, 785,
    ]);

    expect(result[2]).toMatchObject({
      horizon: 1,
      date: null,
      actual: null,
      champion: 36150,
      challenger: 36179,
    });
  });

  it("anchors predictions at the forecast origin", () => {
    const result = buildForecastChartData(
      observations,
      points,
      origin,
    );

    expect(result[1]).toMatchObject({
      actual: 36150,
      champion: 36150,
      challenger: 36150,
    });
  });

  it("supports unavailable forecasts", () => {
    const result = buildForecastChartData(
      observations,
      [],
      origin,
    );

    expect(result).toHaveLength(2);

    expect(
      result.every(
        (row) =>
          row.champion === null &&
          row.challenger === null,
      ),
    ).toBe(true);
  });

  it("preserves missing historical observations", () => {
    const result = buildForecastChartData(
      [
        {
          reporting_period: 783,
          reporting_date: "2026-12-23",
          price: null,
        },
        observations[1],
      ],
      points,
      origin,
    );

    expect(result[0].actual).toBeNull();
  });
});