import type {
  MonitoringDataQuality,
} from "@/lib/api/schemas";

import {
  formatCommodityName,
  formatCount,
  formatReportingDate,
} from "@/lib/formatters";

import {
  ReportingQualityChart,
} from "./monitoring-charts";

interface DataQualityProps {
  quality: MonitoringDataQuality;
}

export function DataQuality({ quality }: DataQualityProps) {
  const coverage = quality.recent_coverage;
  const latest = coverage[coverage.length - 1];

  const lowestCoverage = [...quality.commodity_coverage]
    .sort((a, b) => a.coverage_pct - b.coverage_pct)
    .slice(0, 5);

  return (
    <section className="overflow-hidden rounded-md border border-border bg-surface">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border p-5">
        <div>
          <h2 className="text-lg font-semibold">
            Data quality
          </h2>

          <p className="mt-1 text-sm text-muted">
            Actual price availability across recent reporting periods
          </p>
        </div>

        <span
          className={
            quality.quality_ok
              ? "text-sm font-medium text-[#176b5b]"
              : "text-sm font-medium text-[#b17c2b]"
          }
        >
          {!latest
            ? "Insufficient data"
            : quality.quality_ok
              ? "Pass"
              : "Warning"}
        </span>
      </div>

      {latest ? (
        <div className="grid divide-y divide-border xl:grid-cols-[3fr_2fr] xl:divide-x xl:divide-y-0">
          <div className="min-w-0 p-5">
            <div className="mb-5 flex flex-wrap justify-between gap-4">
              <div>
                <p className="text-sm text-muted">
                  Latest reporting coverage
                </p>

                <p
                  className={`mt-2 text-3xl font-semibold tabular-nums ${
                    latest.coverage_pct <
                    quality.minimum_coverage_pct
                      ? "text-[#b17c2b]"
                      : "text-[#176b5b]"
                  }`}
                >
                  {latest.coverage_pct.toFixed(2)}%
                </p>

                <p className="mt-1 text-xs text-muted">
                  {formatCount(latest.observed_prices)} of{" "}
                  {formatCount(latest.total_series)} prices observed
                </p>
              </div>

              <div className="text-right">
                <p className="text-sm text-muted">
                  Missing prices
                </p>

                <p className="mt-2 text-3xl font-semibold tabular-nums">
                  {formatCount(latest.missing_prices)}
                </p>

                <p className="mt-1 text-xs text-muted">
                  {formatReportingDate(latest.reporting_date)}
                </p>
              </div>
            </div>

            <ReportingQualityChart
              data={coverage}
              threshold={quality.minimum_coverage_pct}
            />

            <p className="mt-3 text-xs leading-relaxed text-muted">
              Data quality requires at least{" "}
              {quality.minimum_coverage_pct}% reporting coverage
              in each of the seven most recent reporting periods.
            </p>
          </div>

          <div className="min-w-0 p-5">
            <h3 className="font-medium">
              Lowest commodity coverage
            </h3>

            <p className="mt-1 text-sm text-muted">
              Five commodities with the lowest latest reporting coverage
            </p>

            <div className="mt-5">
              {lowestCoverage.map((row) => (
                <div
                  key={row.commodity}
                  className="border-b border-border py-3 last:border-b-0"
                >
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-sm font-medium">
                      {formatCommodityName(row.commodity)}
                    </span>

                    <span className="shrink-0 text-sm tabular-nums">
                      {row.coverage_pct.toFixed(2)}%
                    </span>
                  </div>

                  <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-[#e6ede9]">
                    <div
                      className={`h-full ${
                        row.coverage_pct <
                        quality.minimum_coverage_pct
                          ? "bg-[#b17c2b]"
                          : "bg-[#176b5b]"
                      }`}
                      style={{
                        width: `${row.coverage_pct}%`,
                      }}
                    />
                  </div>

                  <p className="mt-1.5 text-xs text-muted">
                    {formatCount(row.observed_prices)} of{" "}
                    {formatCount(row.total_series)} series reported
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : (
        <p className="p-5 text-sm text-muted">
          No reporting coverage available.
        </p>
      )}
    </section>
  );
}