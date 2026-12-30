import { z } from "zod";

// API request constraints
export const seriesIdSchema = z.number().int().min(1).max(2147483647);

export const historyPeriodsSchema = z.number().int().min(1).max(1000);

// Series metadata
export const seriesSchema = z.object({
  series_id: seriesIdSchema,
  province: z.string(),
  commodity: z.string(),
  category: z.string(),
  market_type: z.string(),
  unit: z.string().nullable(),
});

export const seriesListSchema = z.array(seriesSchema);

// Historical price observations
export const priceObservationSchema = z.object({
  reporting_period: z.number().int().nonnegative(),
  reporting_date: z.iso.date(),
  price: z.number().nullable(),
});

export const priceHistorySchema = z.object({
  series: seriesSchema,
  observations: z.array(priceObservationSchema),
});

// Forecast run metadata
export const forecastRunSchema = z.object({
  run_id: z.number().int().positive(),
  generated_at: z.iso.datetime({ offset: true }),
  origin_period: z.number().int().nonnegative(),
  origin_date: z.iso.date(),
  registry_name: z.string(),
  champion_version: z.number().int().positive(),
  challenger_version: z.number().int().positive(),
  dataset_sha256: z.string(),
  policy_version: z.string(),
  total_series: z.number().int().nonnegative(),
  eligible_series: z.number().int().nonnegative(),
  latest_reporting_date: z.iso.date(),
  origin_is_latest: z.boolean(),
});

// Forecast availability and results
export const forecastReasonSchema = z.enum([
  "missing_actual_price",
  "features_not_ready",
  "sequence_not_ready",
]);

export const forecastPointSchema = z.object({
  horizon: z.number().int().min(1).max(7),
  target_reporting_period: z.number().int().nonnegative(),
  target_date: z.iso.date().nullable(),
  champion_price: z.number(),
  challenger_price: z.number(),
  actual_price: z.number().nullable(),
});

export const seriesForecastSchema = z.object({
  series: seriesSchema,
  run: forecastRunSchema,
  origin_price: z.number().nullable(),
  eligible: z.boolean(),
  reason: forecastReasonSchema.nullable(),
  points: z.array(forecastPointSchema),
});

// Market overview response
export const marketPriceSchema = seriesSchema.extend({
  latest_period_price: z.number().nullable(),
  previous_period_price: z.number().nullable(),
  last_observed_price: z.number().nullable(),
  last_observed_date: z.iso.date().nullable(),
  price_change_pct: z.number().nullable(),
  forecast_eligible: z.boolean().nullable(),
  forecast_reason: forecastReasonSchema.nullable(),
});

export const reportingCoverageSchema = z.object({
  reporting_period: z.number().int().nonnegative(),
  reporting_date: z.iso.date(),
  observed_prices: z.number().int().nonnegative(),
});

export const marketOverviewSchema = z.object({
  latest_reporting_date: z.iso.date().nullable(),
  previous_reporting_date: z.iso.date().nullable(),
  latest_run: forecastRunSchema.nullable(),
  recent_coverage: z.array(reportingCoverageSchema),
  prices: z.array(marketPriceSchema),
});

export type MarketPrice = z.infer<typeof marketPriceSchema>;

export type ReportingCoverage = z.infer<
  typeof reportingCoverageSchema
>;

export type MarketOverview = z.infer<typeof marketOverviewSchema>;

// Infer TypeScript types from the validation schemas.
export type Series = z.infer<typeof seriesSchema>;

export type PriceObservation = z.infer<typeof priceObservationSchema>;

export type PriceHistory = z.infer<typeof priceHistorySchema>;

export type ForecastRun = z.infer<typeof forecastRunSchema>;

export type ForecastReason = z.infer<typeof forecastReasonSchema>;

export type ForecastPoint = z.infer<typeof forecastPointSchema>;

export type SeriesForecast = z.infer<typeof seriesForecastSchema>;

export const monitoringRunSchema = z.object({
  run_id: z.number().int().positive(),
  origin_date: z.iso.date(),
  champion_version: z.number().int().positive(),
  challenger_version: z.number().int().positive(),
  total_series: z.number().int().nonnegative(),
  eligible_series: z.number().int().nonnegative(),
  coverage_pct: z.number().min(0).max(100),
});

export const monitoringMetricsSchema = z.object({
  run_id: z.number().int().positive(),
  horizon: z.number().int().min(1).max(7),

  total_points: z.number().int().nonnegative(),
  pending_period: z.number().int().nonnegative(),
  missing_actual: z.number().int().nonnegative(),
  not_prospective: z.number().int().nonnegative(),
  evaluated: z.number().int().nonnegative(),

  champion_mae: z.number().nullable(),
  challenger_mae: z.number().nullable(),

  champion_rmse: z.number().nullable(),
  challenger_rmse: z.number().nullable(),

  champion_mape: z.number().nullable(),
  challenger_mape: z.number().nullable(),
});

const monitoringCoverageSchema = z.object({
  reporting_date: z.iso.date(),
  total_series: z.number().int().nonnegative(),
  observed_prices: z.number().int().nonnegative(),
  missing_prices: z.number().int().nonnegative(),
  coverage_pct: z.number().min(0).max(100),
});

const monitoringCommodityCoverageSchema = z.object({
  commodity: z.string(),
  total_series: z.number().int().nonnegative(),
  observed_prices: z.number().int().nonnegative(),
  missing_prices: z.number().int().nonnegative(),
  coverage_pct: z.number().min(0).max(100),
});

const monitoringDataQualitySchema = z.object({
  quality_ok: z.boolean(),
  minimum_coverage_pct: z.number(),
  recent_coverage: z.array(monitoringCoverageSchema),
  commodity_coverage: z.array(
    monitoringCommodityCoverageSchema,
  ),
});

const monitoringDriftSchema = z.object({
  psi: z.number().nullable(),

  status: z.enum([
    "STABLE",
    "WARNING",
    "SIGNIFICANT SHIFT",
    "INSUFFICIENT DATA",
  ]),

  comparable_series: z.number().int().nonnegative(),
  provisional: z.boolean(),

  comparison: z.array(
    z.object({
      change_band: z.string(),
      reference_pct: z.number(),
      recent_pct: z.number(),
    }),
  ),
});

export const modelMonitoringSchema = z.object({
  latest_run: forecastRunSchema.nullable(),
  runs: z.array(monitoringRunSchema),
  metrics: z.array(monitoringMetricsSchema),
  data_quality: monitoringDataQualitySchema,
  drift: monitoringDriftSchema,
});

export type MonitoringRun = z.infer<
  typeof monitoringRunSchema
>;

export type MonitoringMetrics = z.infer<
  typeof monitoringMetricsSchema
>;

export type MonitoringDataQuality = z.infer<
  typeof monitoringDataQualitySchema
>;

export type MonitoringDrift = z.infer<
  typeof monitoringDriftSchema
>;

export type ModelMonitoring = z.infer<
  typeof modelMonitoringSchema
>;