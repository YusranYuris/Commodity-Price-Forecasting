"use client";

import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { PriceHistory, SeriesForecast } from "@/lib/api/schemas";
import { buildForecastChartData } from "@/lib/forecast-chart";
import { formatPrice, formatReportingDate } from "@/lib/formatters";

type ForecastChartProps = {
  history: PriceHistory;
  forecast: SeriesForecast | null;
};

const COLORS = {
  actual: "#64748b",
  champion: "#176b5b",
  challenger: "#b17c2b",
};

export function ForecastChart({
  history,
  forecast,
}: ForecastChartProps) {
  const hasForecast =
    forecast !== null &&
    forecast.eligible &&
    forecast.points.length > 0;

    const data = buildForecastChartData(
    history.observations,
    hasForecast ? forecast.points : [],
    forecast
        ? {
            period: forecast.run.origin_period,
            date: forecast.run.origin_date,
            price: forecast.origin_price,
        }
        : null,
    );

  const labels = new Map(
    data.map((point) => [
      point.period,
      point.date
        ? formatReportingDate(point.date)
        : point.horizon !== null
          ? `H+${point.horizon}`
          : `Period ${point.period}`,
    ]),
  );

  const getLabel = (period: number) =>
    labels.get(period) ?? `Period ${period}`;

  const tickStep = Math.max(1, Math.ceil(data.length / 7));

  const ticks = data
    .filter(
      (_, index) =>
        index % tickStep === 0 || index === data.length - 1,
    )
    .map((point) => point.period);

  const hasPrices = data.some(
    (point) =>
      point.actual !== null ||
      point.champion !== null ||
      point.challenger !== null,
  );

  return (
    <section className="rounded-md border border-border bg-surface p-5">
      <div className="mb-6">
        <h2 className="text-lg font-semibold">
          Price history &amp; forecast
        </h2>

        <p className="mt-1 text-sm text-muted">
          Historical observations and model predictions by reporting period
        </p>
      </div>

      {hasPrices ? (
        <div className="h-80 w-full min-w-0 md:h-96">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={data}
              margin={{
                top: 20,
                right: 12,
                bottom: 10,
                left: 4,
              }}
            >
              <CartesianGrid
                stroke="var(--color-border)"
                strokeDasharray="3 3"
                vertical={false}
              />

              <XAxis
                dataKey="period"
                type="number"
                domain={["dataMin", "dataMax"]}
                ticks={ticks}
                tickFormatter={getLabel}
                tick={{
                  fill: "var(--color-muted)",
                  fontSize: 11,
                }}
                tickLine={false}
                axisLine={false}
                minTickGap={20}
                allowDecimals={false}
              />

              <YAxis
                domain={["auto", "auto"]}
                tickFormatter={(value) => formatPrice(value)}
                tick={{
                  fill: "var(--color-muted)",
                  fontSize: 11,
                }}
                tickLine={false}
                axisLine={false}
                width={95}
              />

              <Tooltip
                labelFormatter={(period) => getLabel(Number(period))}
                formatter={(value) =>
                  typeof value === "number"
                    ? formatPrice(value)
                    : "—"
                }
                contentStyle={{
                  backgroundColor: "var(--color-surface)",
                  borderColor: "var(--color-border)",
                  borderRadius: 6,
                  fontSize: 12,
                }}
              />

              <Legend
                wrapperStyle={{
                  fontSize: 12,
                  paddingTop: 16,
                }}
              />

              {hasForecast && (
                <ReferenceLine
                  x={forecast.run.origin_period}
                  stroke="var(--color-muted)"
                  strokeDasharray="4 4"
                  label={{
                    value: "Forecast origin",
                    position: "insideTopLeft",
                    fontSize: 11,
                    fill: "var(--color-muted)",
                  }}
                />
              )}

              <Line
                name="Actual price"
                type="linear"
                dataKey="actual"
                stroke={COLORS.actual}
                strokeWidth={2}
                dot={{ r: 1.5 }}
                activeDot={{ r: 4 }}
                connectNulls={false}
                isAnimationActive={false}
              />

              {hasForecast && (
                <>
                  <Line
                    name={`Champion v${forecast.run.champion_version}`}
                    type="linear"
                    dataKey="champion"
                    stroke={COLORS.champion}
                    strokeWidth={2.5}
                    strokeDasharray="6 4"
                    dot={{ r: 3 }}
                    connectNulls={false}
                    isAnimationActive={false}
                  />

                  <Line
                    name={`Challenger v${forecast.run.challenger_version}`}
                    type="linear"
                    dataKey="challenger"
                    stroke={COLORS.challenger}
                    strokeWidth={2.5}
                    strokeDasharray="2 4"
                    dot={{ r: 3 }}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                </>
              )}
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="flex h-64 items-center justify-center">
          <p className="text-sm text-muted">
            No price observations available.
          </p>
        </div>
      )}

      <p className="mt-4 text-xs leading-relaxed text-muted">
        Missing observations are shown as gaps. Forecast lines
        start at the observed origin price. Future dates remain
        pending until their reporting periods become available.
      </p>
    </section>
  );
}