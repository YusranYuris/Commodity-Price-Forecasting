import type { ForecastRun } from "@/lib/api/schemas";
import {
  formatCount,
  formatReportingDate,
} from "@/lib/formatters";

interface ModelSummaryProps {
  run: ForecastRun | null;
}

export function ModelSummary({ run }: ModelSummaryProps) {
  if (!run) {
    return (
      <section className="rounded-md border border-border bg-surface p-5">
        <h2 className="font-semibold">
          No published forecast
        </h2>

        <p className="mt-2 text-sm text-muted">
          Model information will be available after the
          first forecast run is published.
        </p>
      </section>
    );
  }

  const coverage =
    run.total_series > 0
      ? (run.eligible_series / run.total_series) * 100
      : 0;

  return (
    <section className="overflow-hidden rounded-md border border-border bg-surface">
      <div className="border-b border-border p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">
              Published models
            </h2>

            <p className="mt-1 text-sm text-muted">
              {run.registry_name}
            </p>
          </div>

          <span className="text-sm text-muted">
            Run #{run.run_id}
          </span>
        </div>
      </div>

      <div className="grid grid-cols-1 divide-y divide-border sm:grid-cols-2 sm:divide-y-0 lg:grid-cols-4 lg:divide-x">
        <SummaryItem
          label="Champion"
          value={`Version ${run.champion_version}`}
          description="Production forecast"
        />

        <SummaryItem
          label="Challenger"
          value={`Version ${run.challenger_version}`}
          description="Candidate model"
        />

        <div className="p-5">
          <p className="text-sm text-muted">
            Forecast coverage
          </p>

          <p className="mt-2 text-2xl font-semibold tabular-nums">
            {coverage.toFixed(2)}%
          </p>

          <div className="mt-3 h-2 overflow-hidden rounded-full bg-[#e6ede9]">
            <div
              className="h-full bg-[#176b5b]"
              style={{
                width: `${Math.min(coverage, 100)}%`,
              }}
            />
          </div>

          <p className="mt-2 text-xs text-muted">
            {formatCount(run.eligible_series)} of{" "}
            {formatCount(run.total_series)} series
          </p>
        </div>

        <SummaryItem
          label="Forecast origin"
          value={formatReportingDate(run.origin_date)}
          description={
            run.origin_is_latest
              ? "Latest reporting period"
              : "Newer reporting periods available"
          }
        />
      </div>
    </section>
  );
}

function SummaryItem({
  label,
  value,
  description,
}: {
  label: string;
  value: string;
  description: string;
}) {
  return (
    <div className="p-5">
      <p className="text-sm text-muted">{label}</p>

      <p className="mt-2 text-2xl font-semibold">
        {value}
      </p>

      <p className="mt-2 text-xs text-muted">
        {description}
      </p>
    </div>
  );
}