import { AlertCircle } from "lucide-react";

import type {
  ForecastRun,
  MarketPrice,
  PriceHistory,
  SeriesForecast,
} from "@/lib/api/schemas";

import {
  formatCommodityName,
  formatCount,
  formatPrice,
  formatReportingDate,
} from "@/lib/formatters";

import {
  getForecastAvailabilityMessage,
} from "@/lib/forecast";

export function ForecastSummary({
  selected,
  history,
  forecast,
  latestRun,
}: ForecastSummaryProps) {
  const observedCount = history.observations.filter(
    (item) => item.price !== null,
  ).length;

  const finalForecast = forecast?.eligible
    ? forecast.points.find((point) => point.horizon === 7)
    : undefined;

  const availabilityMessage =
    getForecastAvailabilityMessage(forecast, latestRun);

  return (
    <section className="overflow-hidden rounded-md border border-border bg-surface">
      <div className="border-b border-border p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold tracking-tight">
              {formatCommodityName(selected.commodity)}
            </h2>

            <p className="mt-1 text-sm text-muted">
              {selected.province} · Traditional market
            </p>
          </div>

          <span className="font-mono text-xs text-muted">
            Series #{selected.series_id}
          </span>
        </div>
      </div>

      <dl className="grid grid-cols-2 gap-px bg-border xl:grid-cols-4">
        <SummaryMetric
          label="Last observed price"
          value={formatPrice(selected.last_observed_price)}
          detail={
            selected.last_observed_price !== null
              ? `${formatReportingDate(selected.last_observed_date)}${selected.unit ? ` · per ${selected.unit}` : ""}`
              : "No observed prices"
          }
        />

        <SummaryMetric
          label="Historical observations"
          value={formatCount(observedCount)}
          detail={`of ${formatCount(history.observations.length)} reporting periods`}
        />

        <SummaryMetric
          label="Forecast origin"
          value={formatReportingDate(
            forecast?.run.origin_date ?? null,
          )}
          detail={
            forecast
              ? `Run #${forecast.run.run_id}`
              : "No forecast record"
          }
        />

        <SummaryMetric
          label="H+7 Champion forecast"
          value={formatPrice(
            finalForecast?.champion_price ?? null,
          )}
          detail={
            finalForecast
              ? formatReportingDate(finalForecast.target_date) === "—"
                ? "Target date pending"
                : formatReportingDate(finalForecast.target_date)
              : "Forecast unavailable"
          }
        />
      </dl>

      {availabilityMessage && (
        <div className="flex items-start gap-3 border-t border-border bg-background p-5">
          <AlertCircle
            size={18}
            className="mt-0.5 shrink-0 text-warning"
          />

          <div>
            <h3 className="text-sm font-semibold">
              Forecast unavailable
            </h3>

            <p className="mt-1 text-sm leading-relaxed text-muted">
              {availabilityMessage} Historical price data
              can still be explored.
            </p>
          </div>
        </div>
      )}

      {forecast?.eligible && !forecast.run.origin_is_latest && (
        <div className="border-t border-border bg-background p-5 text-sm text-muted">
          This forecast was generated from an earlier
          reporting period. The latest reporting date is{" "}
          {formatReportingDate(
            forecast.run.latest_reporting_date,
          )}.
        </div>
      )}
    </section>
  );
}

export function ForecastDetails({
  forecast,
}: ForecastDetailsProps) {
  if (
    !forecast?.eligible ||
    forecast.points.length === 0
  ) {
    return null;
  }

  return (
    <section className="min-w-0 rounded-md border border-border bg-surface">
      <header className="p-5">
        <h2 className="font-semibold">
          Forecast details
        </h2>

        <p className="mt-1 text-sm text-muted">
          Predictions for the next seven reporting periods
        </p>
      </header>

      <div className="overflow-x-auto border-t border-border">
        <table className="w-full min-w-[660px] text-sm">
          <caption className="sr-only">
            Champion and Challenger forecast comparison
          </caption>

          <thead className="border-b border-border bg-background text-xs text-muted">
            <tr>
              <th scope="col" className="px-5 py-3 text-left">
                Horizon
              </th>

              <th scope="col" className="px-4 py-3 text-left">
                Target date
              </th>

              <th scope="col" className="px-4 py-3 text-right">
                <span className="block text-brand">
                  Champion
                </span>

                <span className="font-mono font-normal">
                  v{forecast.run.champion_version}
                </span>
              </th>

              <th scope="col" className="px-4 py-3 text-right">
                <span className="block">
                  Challenger
                </span>

                <span className="font-mono font-normal">
                  v{forecast.run.challenger_version}
                </span>
              </th>

              <th scope="col" className="px-5 py-3 text-right">
                Actual price
              </th>
            </tr>
          </thead>

          <tbody className="divide-y divide-border">
            {forecast.points.map((point) => (
              <tr
                key={point.horizon}
                className="hover:bg-background"
              >
                <td className="px-5 py-3 font-mono font-medium">
                  H+{point.horizon}
                </td>

                <td className="px-4 py-3 text-muted">
                  {point.target_date
                    ? formatReportingDate(point.target_date)
                    : "Pending"}
                </td>

                <td className="px-4 py-3 text-right font-medium tabular-nums">
                  {formatPrice(point.champion_price)}
                </td>

                <td className="px-4 py-3 text-right tabular-nums">
                  {formatPrice(point.challenger_price)}
                </td>

                <td className="px-5 py-3 text-right tabular-nums">
                  {formatPrice(point.actual_price)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p className="border-t border-border px-5 py-3 text-xs leading-relaxed text-muted">
        Prices are expressed in Indonesian Rupiah
        {forecast.series.unit
          ? ` per ${forecast.series.unit}`
          : ""}
        . Target dates become available as the reporting
        calendar advances.
      </p>
    </section>
  );
}

function SummaryMetric({
  label,
  value,
  detail,
}: SummaryMetricProps) {
  return (
    <div className="min-w-0 bg-surface p-5">
      <dt className="text-sm text-muted">
        {label}
      </dt>

      <dd className="mt-2 text-xl font-semibold tracking-tight tabular-nums">
        {value}
      </dd>

      <dd className="mt-1 text-xs leading-relaxed text-muted">
        {detail}
      </dd>
    </div>
  );
}

interface ForecastSummaryProps {
  selected: MarketPrice;
  history: PriceHistory;
  forecast: SeriesForecast | null;
  latestRun: ForecastRun | null;
}

interface ForecastDetailsProps {
  forecast: SeriesForecast | null;
}

interface SummaryMetricProps {
  label: string;
  value: string;
  detail: string;
}