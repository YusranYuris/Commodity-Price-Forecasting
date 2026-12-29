import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { getLatestForecastRun, getSeries } from "@/lib/api/client";

export const metadata: Metadata = {
  title: "Market Overview",
};

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  const [series, latestRun] = await Promise.all([
    getSeries(),
    getLatestForecastRun(),
  ]);

  const commodityCount = new Set(
    series.map((item) => item.commodity),
  ).size;

  const provinceCount = new Set(
    series.map((item) => item.province),
  ).size;

  const coverage =
    latestRun && latestRun.total_series > 0
      ? (latestRun.eligible_series / latestRun.total_series) * 100
      : null;

  const metrics = [
    {
      label: "Commodities",
      value: commodityCount.toLocaleString("en-US"),
    },
    {
      label: "Provinces",
      value: provinceCount.toLocaleString("en-US"),
    },
    {
      label: "Price series",
      value: series.length.toLocaleString("en-US"),
    },
    {
      label: "Forecast coverage",
      value: coverage !== null ? `${coverage.toFixed(2)}%` : "—",
    },
  ];

  return (
    <>
      <PageHeader
        title="Market Overview"
        description="Monitor commodity prices, regional trends, and forecast availability across Indonesia."
      />

      <dl className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {metrics.map(({ label, value }) => (
          <div
            key={label}
            className="rounded-md border border-border bg-surface p-5"
          >
            <dt className="text-sm text-muted">{label}</dt>

            <dd className="mt-2 text-3xl font-semibold tracking-tight tabular-nums">
              {value}
            </dd>
          </div>
        ))}
      </dl>

      {latestRun ? (
        <section className="mt-6 rounded-md border border-border bg-surface p-5">
          <h2 className="font-semibold">Latest forecast run</h2>

          <dl className="mt-4 grid gap-4 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-muted">Run ID</dt>
              <dd className="mt-1 font-mono">
                {latestRun.run_id}
              </dd>
            </div>

            <div>
              <dt className="text-muted">Forecast origin</dt>
              <dd className="mt-1">{latestRun.origin_date}</dd>
            </div>

            <div>
              <dt className="text-muted">Latest reporting date</dt>
              <dd className="mt-1">
                {latestRun.latest_reporting_date}
              </dd>
            </div>
          </dl>
        </section>
      ) : (
        <p className="mt-6 text-sm text-muted">
          No forecast run has been published yet.
        </p>
      )}
    </>
  );
}