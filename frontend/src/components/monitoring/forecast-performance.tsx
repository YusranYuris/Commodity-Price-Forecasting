"use client";

import { useState } from "react";
import { Clock } from "lucide-react";

import type {
  MonitoringRun,
  MonitoringMetrics,
} from "@/lib/api/schemas";

import {
  formatCount,
  formatPrice,
  formatReportingDate,
} from "@/lib/formatters";

interface ForecastPerformanceProps {
  runs: MonitoringRun[];
  metrics: MonitoringMetrics[];
}

export function ForecastPerformance({
  runs,
  metrics,
}: ForecastPerformanceProps) {
  const [selectedRunId, setSelectedRunId] = useState(
    runs[0]?.run_id ?? null,
  );

  const selectedRun =
    runs.find((run) => run.run_id === selectedRunId)
    ?? runs[0];

  const rows = metrics
    .filter((row) => row.run_id === selectedRun?.run_id)
    .sort((a, b) => a.horizon - b.horizon);

  const totals = rows.reduce(
    (acc, row) => ({
      pending: acc.pending + row.pending_period,
      missing: acc.missing + row.missing_actual,
      excluded: acc.excluded + row.not_prospective,
      evaluated: acc.evaluated + row.evaluated,
    }),
    {
      pending: 0,
      missing: 0,
      excluded: 0,
      evaluated: 0,
    },
  );

  const evaluationStats = [
    {
      label: "Pending period",
      value: totals.pending,
    },
    {
      label: "Missing actual",
      value: totals.missing,
    },
    {
      label: "Not prospective",
      value: totals.excluded,
    },
    {
      label: "Evaluated",
      value: totals.evaluated,
    },
  ];

  return (
    <section className="overflow-hidden rounded-md border border-border bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-border p-5">
        <div>
          <h2 className="text-lg font-semibold">
            Forecast performance
          </h2>

          <p className="mt-1 text-sm text-muted">
            Champion and Challenger evaluation by forecast horizon
          </p>
        </div>

        {runs.length > 0 && (
          <div>
            <label
              htmlFor="monitoring-run"
              className="mb-1 block text-xs text-muted"
            >
              Forecast run
            </label>

            <select
              id="monitoring-run"
              value={selectedRun.run_id}
              onChange={(event) =>
                setSelectedRunId(Number(event.target.value))
              }
              className="rounded-md border border-border bg-surface px-3 py-2 text-sm"
            >
              {runs.map((run) => (
                <option
                  key={run.run_id}
                  value={run.run_id}
                >
                  Run #{run.run_id} —{" "}
                  {formatReportingDate(run.origin_date)}
                </option>
              ))}
            </select>
          </div>
        )}
      </div>

      {rows.length === 0 ? (
        <p className="p-5 text-sm text-muted">
          No forecast points available for evaluation.
        </p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-5 border-b border-border p-5 lg:grid-cols-4">
            {evaluationStats.map((stat) => (
              <div key={stat.label}>
                <p className="text-sm text-muted">
                  {stat.label}
                </p>

                <p className="mt-2 text-2xl font-semibold tabular-nums">
                  {formatCount(stat.value)}
                </p>
              </div>
            ))}
          </div>

          {totals.evaluated === 0 && (
            <div className="flex items-start gap-3 border-b border-border bg-[#f6f7f5] p-5">
              <Clock
                size={20}
                className="mt-0.5 shrink-0 text-muted"
              />

              <div>
                <p className="font-medium">
                  Awaiting eligible actual observations
                </p>

                <p className="mt-1 text-sm text-muted">
                  Accuracy metrics cannot be calculated until
                  valid target prices become available.
                </p>
              </div>
            </div>
          )}

          <div className="px-5 pt-5">
            <p className="text-sm text-muted">
              Champion v{selectedRun.champion_version} ·
              Challenger v{selectedRun.challenger_version}
            </p>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[850px] text-sm">
              <thead className="text-xs text-muted">
                <tr>
                  <th
                    rowSpan={2}
                    className="px-5 py-3 text-left"
                  >
                    Horizon
                  </th>

                  <th
                    rowSpan={2}
                    className="px-3 py-3 text-right"
                  >
                    Evaluated
                  </th>

                  <th
                    colSpan={3}
                    className="px-3 py-3 text-center text-[#176b5b]"
                  >
                    Champion
                  </th>

                  <th
                    colSpan={3}
                    className="px-3 py-3 text-center"
                  >
                    Challenger
                  </th>
                </tr>

                <tr className="border-b border-border">
                  {[
                    "MAE", "RMSE", "MAPE",
                    "MAE", "RMSE", "MAPE",
                  ].map((label, index) => (
                    <th
                      key={`${label}-${index}`}
                      className="px-3 py-2 text-right"
                    >
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>

              <tbody>
                {rows.map((row) => (
                  <tr
                    key={row.horizon}
                    className="border-b border-border last:border-b-0"
                  >
                    <td className="px-5 py-4 font-medium">
                      H+{row.horizon}
                    </td>

                    <td className="px-3 py-4 text-right tabular-nums text-muted">
                      {formatCount(row.evaluated)} /{" "}
                      {formatCount(row.total_points)}
                    </td>

                    <MetricCell value={row.champion_mae} />
                    <MetricCell value={row.champion_rmse} />

                    <MetricCell
                      value={row.champion_mape}
                      percentage
                    />

                    <MetricCell value={row.challenger_mae} />
                    <MetricCell value={row.challenger_rmse} />

                    <MetricCell
                      value={row.challenger_mape}
                      percentage
                    />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <p className="border-t border-border p-5 text-xs leading-relaxed text-muted">
            Only prospective forecasts with eligible actual
            observations are included in accuracy evaluation.
          </p>
        </>
      )}
    </section>
  );
}

function MetricCell({
  value,
  percentage = false,
}: {
  value: number | null;
  percentage?: boolean;
}) {
  return (
    <td className="px-3 py-4 text-right tabular-nums">
      {value === null
        ? "—"
        : percentage
          ? `${value.toFixed(3)}%`
          : formatPrice(value)}
    </td>
  );
}