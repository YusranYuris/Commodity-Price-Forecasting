import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";

import {
  ForecastAvailability,
  MarketSummary,
} from "@/components/overview/market-summary";

import {
  ReportingCoverageChart,
} from "@/components/overview/reporting-coverage";

import {
  MarketPriceTable,
} from "@/components/overview/market-price-table";

import { getMarketOverview } from "@/lib/api/client";
import { formatReportingDate } from "@/lib/formatters";

export const metadata: Metadata = {
  title: "Market Overview",
};

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  const overview = await getMarketOverview();

  return (
    <>
      <PageHeader
        title="Market Overview"
        description="Monitor commodity prices, regional trends, and forecast availability across Indonesia."
        aside={
          <div>
            <p className="text-xs text-muted">
              Latest reporting date
            </p>

            <p className="mt-1 text-sm font-medium">
              {formatReportingDate(
                overview.latest_reporting_date,
              )}
            </p>
          </div>
        }
      />

      <div className="space-y-6">
        <MarketSummary
          prices={overview.prices}
          run={overview.latest_run}
        />

        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.8fr)_minmax(0,1fr)]">
          <ReportingCoverageChart
            coverage={overview.recent_coverage}
            totalSeries={overview.prices.length}
          />

          <ForecastAvailability
            run={overview.latest_run}
          />
        </div>

        <MarketPriceTable
          prices={overview.prices}
          latestDate={overview.latest_reporting_date}
        />
      </div>
    </>
  );
}