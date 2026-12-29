"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ReportingCoverage } from "@/lib/api/schemas";
import {
  formatCount,
  formatPercent,
  formatReportingDate,
} from "@/lib/formatters";

export function ReportingCoverageChart({
  coverage,
  totalSeries,
}: ReportingCoverageChartProps) {
  const latest = coverage.at(-1);

  if (!latest || totalSeries === 0) {
    return (
      <section className="rounded-md border border-border bg-surface p-5">
        <h2 className="font-semibold">Reporting coverage</h2>

        <p className="mt-4 text-sm text-muted">
          No reporting coverage data is available.
        </p>
      </section>
    );
  }

  const latestCoverage =
    (latest.observed_prices / totalSeries) * 100;

  const chartData = coverage.map((item) => ({
    date: formatReportingDate(item.reporting_date, true),
    coverage: Number(
      ((item.observed_prices / totalSeries) * 100).toFixed(2),
    ),
  }));

  return (
    <section className="min-w-0 rounded-md border border-border bg-surface p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="font-semibold">Reporting coverage</h2>

          <p className="mt-1 text-sm text-muted">
            Actual price availability by reporting period
          </p>
        </div>

        <div className="text-right">
          <p className="text-2xl font-semibold tabular-nums">
            {formatPercent(latestCoverage)}
          </p>

          <p className="mt-1 text-xs text-muted">
            {formatCount(latest.observed_prices)} of{" "}
            {formatCount(totalSeries)} reported
          </p>
        </div>
      </div>

      <div className="mt-6 h-60 w-full min-w-0">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart
            data={chartData}
            accessibilityLayer
            margin={{ top: 5, right: 5, bottom: 0, left: 0 }}
          >
            <CartesianGrid
              vertical={false}
              stroke="var(--color-border)"
              strokeDasharray="3 3"
            />

            <XAxis
              dataKey="date"
              axisLine={false}
              tickLine={false}
              tickMargin={10}
              tick={{
                fontSize: 11,
                fill: "var(--color-muted)",
              }}
            />

            <YAxis
              domain={[0, 100]}
              ticks={[0, 25, 50, 75, 100]}
              tickFormatter={(value) => `${value}%`}
              axisLine={false}
              tickLine={false}
              width={42}
              tick={{
                fontSize: 11,
                fill: "var(--color-muted)",
              }}
            />

            <Tooltip
              formatter={(value) =>
                typeof value === "number"
                  ? formatPercent(value)
                  : "—"
              }
              cursor={{
                fill: "var(--color-brand-soft)",
              }}
              contentStyle={{
                backgroundColor: "var(--color-surface)",
                borderColor: "var(--color-border)",
                borderRadius: 6,
                fontSize: 13,
              }}
            />

            <Bar
              dataKey="coverage"
              name="Reporting coverage"
              fill="var(--color-brand)"
              radius={[3, 3, 0, 0]}
              maxBarSize={55}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}

interface ReportingCoverageChartProps {
  coverage: ReportingCoverage[];
  totalSeries: number;
}