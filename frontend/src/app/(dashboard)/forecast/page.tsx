import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { PageHeader } from "@/components/layout/page-header";

import {
  ForecastSelector,
} from "@/components/forecast/forecast-selector";

import {
  ForecastSummary,
  ForecastDetails,
} from "@/components/forecast/forecast-details";

import {
  getMarketOverview,
  getPriceHistory,
  getSeriesForecast,
} from "@/lib/api/client";

import {
  resolveHistoryPeriods,
  selectForecastSeries,
} from "@/lib/forecast";

import { ForecastChart } from "@/components/forecast/forecast-chart";

export const metadata: Metadata = {
  title: "Forecast Explorer",
};

export const dynamic = "force-dynamic";

export default async function ForecastPage({
  searchParams,
}: ForecastPageProps) {
  const [params, overview] = await Promise.all([
    searchParams,
    getMarketOverview(),
  ]);

  if (overview.prices.length === 0) {
    return (
      <>
        <PageHeader
          title="Forecast Explorer"
          description="Explore historical commodity prices and forecasts."
        />

        <p className="text-sm text-muted">
          No price series are available.
        </p>
      </>
    );
  }

  const selected = selectForecastSeries(
    overview.prices,
    params.seriesId,
  );

  if (!selected) {
    notFound();
  }

  const periods = resolveHistoryPeriods(params.periods);

  const [history, forecast] = await Promise.all([
    getPriceHistory(selected.series_id, periods),
    getSeriesForecast(selected.series_id),
  ]);

  const options = overview.prices.map((item) => ({
    series_id: item.series_id,
    commodity: item.commodity,
    province: item.province,
    forecast_eligible: item.forecast_eligible,
  }));

  return (
    <>
      <PageHeader
        title="Forecast Explorer"
        description="Explore historical commodity prices and forecasts for the next seven reporting periods."
      />

      <div className="space-y-6">
        <ForecastSelector
          key={`${selected.series_id}-${periods}`}
          options={options}
          selected={{
            series_id: selected.series_id,
            commodity: selected.commodity,
            province: selected.province,
            forecast_eligible: selected.forecast_eligible,
          }}
          initialPeriods={periods}
        />

        <ForecastSummary
          selected={selected}
          history={history}
          forecast={forecast}
          latestRun={overview.latest_run}
        />

        <ForecastChart history={history} forecast={forecast} />

        <ForecastDetails forecast={forecast} />
      </div>
    </>
  );
}

interface ForecastPageProps {
  searchParams: Promise<{
    seriesId?: string | string[];
    periods?: string | string[];
  }>;
}