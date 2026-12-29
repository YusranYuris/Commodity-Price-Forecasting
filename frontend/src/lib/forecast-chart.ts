import type { PriceHistory, SeriesForecast } from "@/lib/api/schemas";

export type ForecastChartPoint = {
  period: number;
  date: string | null;
  horizon: number | null;
  actual: number | null;
  champion: number | null;
  challenger: number | null;
};

type ForecastOrigin = {
  period: number;
  date: string;
  price: number | null;
};

// Combine historical observations and forecasts by reporting period.
export function buildForecastChartData(
  observations: PriceHistory["observations"],
  points: SeriesForecast["points"],
  origin: ForecastOrigin | null,
): ForecastChartPoint[] {
  const rows = new Map<number, ForecastChartPoint>();

  for (const observation of observations) {
    rows.set(observation.reporting_period, {
      period: observation.reporting_period,
      date: observation.reporting_date,
      horizon: null,
      actual: observation.price,
      champion: null,
      challenger: null,
    });
  }

  // Anchor both forecast lines at the forecast origin.
  if (origin !== null && points.length > 0) {
    const existing = rows.get(origin.period);

    rows.set(origin.period, {
      period: origin.period,
      date: origin.date,
      horizon: null,
      actual: existing ? existing.actual : origin.price,
      champion: origin.price,
      challenger: origin.price,
    });
  }

  for (const point of points) {
    const existing = rows.get(point.target_reporting_period);

    rows.set(point.target_reporting_period, {
      period: point.target_reporting_period,
      date: point.target_date ?? existing?.date ?? null,
      horizon: point.horizon,
      actual: point.actual_price ?? existing?.actual ?? null,
      champion: point.champion_price,
      challenger: point.challenger_price,
    });
  }

  return [...rows.values()].sort(
    (a, b) => a.period - b.period,
  );
}