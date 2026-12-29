import { seriesIdSchema } from "./api/schemas";

import type {
  MarketPrice,
  SeriesForecast,
  ForecastRun,
} from "./api/schemas";

// Select a requested series or prefer an eligible series by default.
export function selectForecastSeries<T extends ForecastSeriesOption>(
  options: T[],
  seriesId: string | string[] | undefined,
): T | undefined {
  if (seriesId === undefined) {
    return (
      options.find((item) => item.forecast_eligible === true) ??
      options[0]
    );
  }

  if (
    typeof seriesId !== "string" ||
    !/^\d+$/.test(seriesId)
  ) {
    return undefined;
  }

  const result = seriesIdSchema.safeParse(Number(seriesId));

  if (!result.success) {
    return undefined;
  }

  return options.find(
    (item) => item.series_id === result.data,
  );
}

// Restrict the explorer to supported history ranges.
export function resolveHistoryPeriods(
  value: string | string[] | undefined,
): HistoryPeriods {
  return (
    HISTORY_PERIODS.find(
      (periods) => String(periods) === value,
    ) ?? 90
  );
}

// Explain why forecast results are unavailable.
export function getForecastAvailabilityMessage(
  forecast: SeriesForecast | null,
  latestRun: ForecastRun | null,
): string | null {
  if (!forecast) {
    return latestRun
      ? "This series is not included in the latest published forecast run."
      : "No forecast run has been published yet.";
  }

  if (forecast.eligible) {
    return forecast.points.length === 0
      ? "No forecast points are available for this series."
      : null;
  }

  switch (forecast.reason) {
    case "missing_actual_price":
      return "The actual price at the forecast origin is missing.";

    case "features_not_ready":
      return "The required forecasting features are not available.";

    case "sequence_not_ready":
      return "The series does not have sufficient historical observations for forecasting.";

    default:
      return "A forecast is not available for this series.";
  }
}

export type ForecastSeriesOption = Pick<
  MarketPrice,
  "series_id" | "commodity" | "province" | "forecast_eligible"
>;

export const HISTORY_PERIODS = [30, 90, 180] as const;

export type HistoryPeriods = (typeof HISTORY_PERIODS)[number];