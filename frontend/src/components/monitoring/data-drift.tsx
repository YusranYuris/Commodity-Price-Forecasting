import { AlertTriangle } from "lucide-react";

import type {
  MonitoringDrift,
} from "@/lib/api/schemas";

import { formatCount } from "@/lib/formatters";

import {
  DriftDistributionChart,
} from "./monitoring-charts";

interface DataDriftProps {
  drift: MonitoringDrift;
}

const STATUS_STYLES: Record<
  MonitoringDrift["status"],
  string
> = {
  STABLE: "text-[#176b5b]",
  WARNING: "text-[#b17c2b]",
  "SIGNIFICANT SHIFT": "text-red-700",
  "INSUFFICIENT DATA": "text-muted",
};

export function DataDrift({ drift }: DataDriftProps) {
  return (
    <section className="overflow-hidden rounded-md border border-border bg-surface">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border p-5">
        <div>
          <h2 className="text-lg font-semibold">
            Price change drift
          </h2>

          <p className="mt-1 text-sm text-muted">
            Compare recent and reference price-change distributions
          </p>
        </div>

        <span
          className={`text-sm font-medium ${
            STATUS_STYLES[drift.status]
          }`}
        >
          {drift.status}
        </span>
      </div>

      <div className="grid grid-cols-2 divide-x divide-border border-b border-border">
        <div className="p-5">
          <p className="text-sm text-muted">
            Population Stability Index
          </p>

          <p className="mt-2 text-3xl font-semibold tabular-nums">
            {drift.psi?.toFixed(4) ?? "—"}
          </p>
        </div>

        <div className="p-5">
          <p className="text-sm text-muted">
            Comparable series
          </p>

          <p className="mt-2 text-3xl font-semibold tabular-nums">
            {formatCount(drift.comparable_series)}
          </p>
        </div>
      </div>

      {drift.provisional && (
        <div className="flex items-start gap-3 border-b border-border bg-[#faf7ed] p-5">
          <AlertTriangle
            size={20}
            className="mt-0.5 shrink-0 text-[#b17c2b]"
          />

          <div>
            <p className="text-sm font-medium">
              Provisional drift result
            </p>

            <p className="mt-1 text-sm text-muted">
              Recent reporting coverage is incomplete.
              Interpret the drift result with caution.
            </p>
          </div>
        </div>
      )}

      {drift.comparison.length > 0 ? (
        <div className="p-5">
          <div className="mb-4">
            <h3 className="font-medium">
              Price change distribution
            </h3>

            <p className="mt-1 text-sm text-muted">
              30 reference periods compared with 7 recent periods
            </p>
          </div>

          <DriftDistributionChart
            data={drift.comparison}
          />
        </div>
      ) : (
        <p className="p-5 text-sm text-muted">
          Insufficient comparable observations to calculate drift.
        </p>
      )}

      <div className="grid grid-cols-1 gap-4 border-t border-border p-5 sm:grid-cols-3">
        <div>
          <p className="text-sm font-medium text-[#176b5b]">
            Stable
          </p>
          <p className="mt-1 text-xs text-muted">
            PSI below 0.10
          </p>
        </div>

        <div>
          <p className="text-sm font-medium text-[#b17c2b]">
            Warning
          </p>
          <p className="mt-1 text-xs text-muted">
            0.10 to below 0.25
          </p>
        </div>

        <div>
          <p className="text-sm font-medium text-red-700">
            Significant shift
          </p>
          <p className="mt-1 text-xs text-muted">
            PSI 0.25 or above
          </p>
        </div>
      </div>
    </section>
  );
}