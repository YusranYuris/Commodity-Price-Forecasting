"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type {
  MonitoringDataQuality,
  MonitoringDrift,
} from "@/lib/api/schemas";

import { formatReportingDate } from "@/lib/formatters";

const COLORS = {
  primary: "#176b5b",
  reference: "#94a3b8",
  warning: "#b17c2b",
};

const TOOLTIP_STYLE = {
  backgroundColor: "var(--color-surface)",
  borderColor: "var(--color-border)",
  borderRadius: 6,
  fontSize: 12,
};

const AXIS_STYLE = {
  fill: "var(--color-muted)",
  fontSize: 11,
};

function formatShortDate(date: string) {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(new Date(date));
}

interface ReportingChartProps {
  data: MonitoringDataQuality["recent_coverage"];
  threshold: number;
}

export function ReportingQualityChart({
  data,
  threshold,
}: ReportingChartProps) {
  return (
    <div className="h-64 w-full min-w-0">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          margin={{
            top: 20,
            right: 10,
            bottom: 4,
            left: 0,
          }}
        >
          <CartesianGrid
            stroke="var(--color-border)"
            strokeDasharray="3 3"
            vertical={false}
          />

          <XAxis
            dataKey="reporting_date"
            tickFormatter={formatShortDate}
            tick={AXIS_STYLE}
            axisLine={false}
            tickLine={false}
            minTickGap={12}
          />

          <YAxis
            domain={[0, 100]}
            ticks={[0, 25, 50, 75, 100]}
            tickFormatter={(value) => `${value}%`}
            tick={AXIS_STYLE}
            axisLine={false}
            tickLine={false}
            width={45}
          />

          <Tooltip
            contentStyle={TOOLTIP_STYLE}
            labelFormatter={(date) =>
              formatReportingDate(String(date))
            }
            formatter={(value) =>
              typeof value === "number"
                ? `${value.toFixed(2)}%`
                : "—"
            }
          />

          <Bar
            dataKey="coverage_pct"
            name="Reporting coverage"
            radius={[3, 3, 0, 0]}
            maxBarSize={60}
            isAnimationActive={false}
          >
            {data.map((row) => (
              <Cell
                key={row.reporting_date}
                fill={
                  row.coverage_pct >= threshold
                    ? COLORS.primary
                    : COLORS.warning
                }
              />
            ))}
          </Bar>

          <ReferenceLine
            y={threshold}
            stroke={COLORS.warning}
            strokeDasharray="5 4"
            label={{
              value: `${threshold}% threshold`,
              position: "insideTopRight",
              fill: COLORS.warning,
              fontSize: 11,
            }}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

interface DriftChartProps {
  data: MonitoringDrift["comparison"];
}

export function DriftDistributionChart({
  data,
}: DriftChartProps) {
  return (
    <div className="h-72 w-full min-w-0">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={data}
          layout="vertical"
          margin={{
            top: 10,
            right: 15,
            bottom: 5,
            left: 0,
          }}
        >
          <CartesianGrid
            stroke="var(--color-border)"
            strokeDasharray="3 3"
            horizontal={false}
          />

          <XAxis
            type="number"
            domain={[0, 100]}
            ticks={[0, 25, 50, 75, 100]}
            tickFormatter={(value) => `${value}%`}
            tick={AXIS_STYLE}
            axisLine={false}
            tickLine={false}
          />

          <YAxis
            type="category"
            dataKey="change_band"
            tick={AXIS_STYLE}
            axisLine={false}
            tickLine={false}
            width={85}
          />

          <Tooltip
            contentStyle={TOOLTIP_STYLE}
            formatter={(value) =>
              typeof value === "number"
                ? `${value.toFixed(2)}%`
                : "—"
            }
          />

          <Legend
            wrapperStyle={{
              fontSize: 12,
              paddingTop: 12,
            }}
          />

          <Bar
            name="Reference"
            dataKey="reference_pct"
            fill={COLORS.reference}
            radius={[0, 3, 3, 0]}
            maxBarSize={18}
            isAnimationActive={false}
          />

          <Bar
            name="Recent"
            dataKey="recent_pct"
            fill={COLORS.primary}
            radius={[0, 3, 3, 0]}
            maxBarSize={18}
            isAnimationActive={false}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}