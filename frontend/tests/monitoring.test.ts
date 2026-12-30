import { describe, expect, it } from "vitest";

import {
  monitoringMetricsSchema,
  modelMonitoringSchema
} from "../src/lib/api/schemas";

const pendingMetrics = {
  run_id: 1,
  horizon: 1,

  total_points: 166,
  pending_period: 166,
  missing_actual: 0,
  not_prospective: 0,
  evaluated: 0,

  champion_mae: null,
  challenger_mae: null,

  champion_rmse: null,
  challenger_rmse: null,

  champion_mape: null,
  challenger_mape: null,
};

describe("monitoringMetricsSchema", () => {
  it("accepts unavailable performance metrics", () => {
    const result = monitoringMetricsSchema.safeParse(
      pendingMetrics,
    );

    expect(result.success).toBe(true);
  });

  it("rejects unsupported forecast horizons", () => {
    const result = monitoringMetricsSchema.safeParse({
      ...pendingMetrics,
      horizon: 8,
    });

    expect(result.success).toBe(false);
  });

  it("rejects negative evaluation counts", () => {
    const result = monitoringMetricsSchema.safeParse({
      ...pendingMetrics,
      evaluated: -1,
    });

    expect(result.success).toBe(false);
  });
});

const emptyMonitoring = {
  latest_run: null,
  runs: [],
  metrics: [],
  data_quality: {
    quality_ok: false,
    minimum_coverage_pct: 90,
    recent_coverage: [],
    commodity_coverage: [],
  },
  drift: {
    psi: null,
    status: "INSUFFICIENT DATA",
    comparable_series: 0,
    provisional: false,
    comparison: [],
  },
};

describe("modelMonitoringSchema", () => {
  it("accepts insufficient monitoring data", () => {
    const result = modelMonitoringSchema.safeParse(
      emptyMonitoring,
    );

    expect(result.success).toBe(true);
  });

  it("rejects an invalid drift status", () => {
    const result = modelMonitoringSchema.safeParse({
      ...emptyMonitoring,
      drift: {
        ...emptyMonitoring.drift,
        status: "UNKNOWN",
      },
    });

    expect(result.success).toBe(false);
  });
});