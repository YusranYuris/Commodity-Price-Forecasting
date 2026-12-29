import type { ForecastRun, MarketPrice } from "@/lib/api/schemas";
import {
  formatCount,
  formatPercent,
  formatReportingDate,
} from "@/lib/formatters";

export function MarketSummary({ prices, run }: MarketSummaryProps) {
  const commodityCount = new Set(
    prices.map((item) => item.commodity),
  ).size;

  const provinceCount = new Set(
    prices.map((item) => item.province),
  ).size;

  const coverage =
    run && run.total_series > 0
      ? (run.eligible_series / run.total_series) * 100
      : null;

  const metrics = [
    {
      label: "Commodities",
      value: formatCount(commodityCount),
    },
    {
      label: "Provinces",
      value: formatCount(provinceCount),
    },
    {
      label: "Price series",
      value: formatCount(prices.length),
    },
    {
      label: "Forecast coverage",
      value: formatPercent(coverage),
    },
  ];

  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-md border border-border bg-border xl:grid-cols-4">
      {metrics.map(({ label, value }) => (
        <div key={label} className="bg-surface p-5">
          <dt className="text-sm font-medium text-muted">
            {label}
          </dt>

          <dd className="mt-3 text-3xl font-semibold tracking-tight tabular-nums">
            {value}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export function ForecastAvailability({
  run,
}: ForecastAvailabilityProps) {
  return (
    <section className="rounded-md border border-border bg-surface p-5">
      <h2 className="text-base font-semibold">
        Forecast availability
      </h2>

      {run ? (
        <ForecastRunDetails run={run} />
      ) : (
        <p className="mt-4 text-sm text-muted">
          No forecast run has been published yet.
        </p>
      )}
    </section>
  );
}

function ForecastRunDetails({ run }: ForecastRunDetailsProps) {
  const coverage =
    run.total_series > 0
      ? (run.eligible_series / run.total_series) * 100
      : 0;

  const unavailable = run.total_series - run.eligible_series;

  return (
    <>
      <p className="mt-1 text-sm text-muted">
        Run #{run.run_id} · {formatReportingDate(run.origin_date)}
      </p>

      <div className="mt-6">
        <p className="text-3xl font-semibold tabular-nums">
          {formatCount(run.eligible_series)}
        </p>

        <p className="mt-1 text-sm text-muted">
          Eligible forecast series
        </p>
      </div>

      <div
        role="img"
        aria-label={`${formatPercent(coverage)} of series have forecasts`}
        className="mt-4 h-2 overflow-hidden rounded-sm bg-brand-soft"
      >
        <div
          className="h-full bg-brand"
          style={{ width: `${coverage}%` }}
        />
      </div>

      <div className="mt-2 flex justify-between gap-2 text-xs text-muted">
        <span>{formatPercent(coverage)} coverage</span>
        <span>{formatCount(unavailable)} unavailable</span>
      </div>

      <dl className="mt-6 space-y-3 border-t border-border pt-4 text-sm">
        <div className="flex justify-between">
          <dt className="text-muted">Champion</dt>

          <dd className="font-mono font-medium">
            v{run.champion_version}
          </dd>
        </div>

        <div className="flex justify-between">
          <dt className="text-muted">Challenger</dt>

          <dd className="font-mono font-medium">
            v{run.challenger_version}
          </dd>
        </div>
      </dl>

      {!run.origin_is_latest && (
        <p className="mt-4 rounded-sm border border-border bg-background p-3 text-xs leading-relaxed text-muted">
          The latest forecast run predates the most recent
          reporting period.
        </p>
      )}
    </>
  );
}

interface MarketSummaryProps {
  prices: MarketPrice[];
  run: ForecastRun | null;
}

interface ForecastAvailabilityProps {
  run: ForecastRun | null;
}

interface ForecastRunDetailsProps {
  run: ForecastRun;
}