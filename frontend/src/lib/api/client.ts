import "server-only";

import { cache } from "react";
import type { z } from "zod";

import {
  forecastRunSchema,
  historyPeriodsSchema,
  priceHistorySchema,
  seriesForecastSchema,
  seriesIdSchema,
  seriesListSchema,
  marketOverviewSchema,
  modelMonitoringSchema
} from "./schemas";

// Retrieve available commodity and province combinations.
export const getSeries = cache(async () => {
  return requestApi("/series", seriesListSchema);
});

// Retrieve historical prices for a single series.
export const getPriceHistory = cache(
  async (seriesId: number, periods: number = 90) => {
    const id = seriesIdSchema.parse(seriesId);
    const limit = historyPeriodsSchema.parse(periods);

    return requestApi(
      `/series/${id}/history?periods=${limit}`,
      priceHistorySchema,
    );
  },
);

// Retrieve the most recently published forecast run.
export const getLatestForecastRun = cache(async () => {
  return requestOptionalApi(
    "/forecast-runs/latest",
    forecastRunSchema,
  );
});

// Retrieve forecast availability and predictions for a series.
export const getSeriesForecast = cache(async (seriesId: number) => {
  const id = seriesIdSchema.parse(seriesId);

  return requestOptionalApi(
    `/series/${id}/forecast`,
    seriesForecastSchema,
  );
});

// Retrieve the consolidated market overview.
export const getMarketOverview = cache(async () => {
  return requestApi("/overview", marketOverviewSchema);
});

async function requestApi<T>(
  path: string,
  schema: z.ZodType<T>,
): Promise<T> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1${path}`, {
    method: "GET",
    headers: {
      Accept: "application/json",
    },
    cache: "no-store",
    signal: AbortSignal.timeout(20000),
  });

  if (!response.ok) {
    throw new ApiHttpError(response.status);
  }

  const data: unknown = await response.json();

  return schema.parse(data);
}

// A missing forecast is a valid application state.
async function requestOptionalApi<T>(
  path: string,
  schema: z.ZodType<T>,
): Promise<T | null> {
  try {
    return await requestApi(path, schema);
  } catch (error: unknown) {
    if (error instanceof ApiHttpError && error.status === 404) {
      return null;
    }

    throw error;
  }
}

function getApiBaseUrl(): string {
  const value = process.env.FORECAST_API_URL;

  if (!value) {
    throw new Error("FORECAST_API_URL is not configured.");
  }

  const url = new URL(value);

  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.pathname !== "/" ||
    url.search ||
    url.hash ||
    url.username ||
    url.password
  ) {
    throw new Error("FORECAST_API_URL must be a valid base URL.");
  }

  return url.origin;
}

class ApiHttpError extends Error {
  constructor(public readonly status: number) {
    super(`Forecasting API returned HTTP ${status}.`);
    this.name = "ApiHttpError";
  }
}

export const getModelMonitoring = cache(async () => {
  return requestApi(
    "/monitoring",
    modelMonitoringSchema,
  );
});