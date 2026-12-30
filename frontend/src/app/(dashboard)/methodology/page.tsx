import type { Metadata } from "next";
import { ArrowDown, ExternalLink } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = {
  title: "Methodology",
};

export const dynamic = "force-static";

export default function MethodologyPage() {
  return (
    <>
      <PageHeader
        title="Methodology"
        description="Understanding the data, forecasting approach, and model lifecycle behind this platform."
      />

      <div className="mt-7 space-y-6">
        {/* Dataset and forecasting approach */}
        <section className="rounded-md border border-border bg-surface p-6">
          <h2 className="text-lg font-semibold">
            Data & forecasting approach
          </h2>

          <p className="mt-3 text-sm leading-relaxed text-muted">
            This project uses historical provincial food prices
            from Indonesia&apos;s PIHPS, covering 21 commodities
            across 34 provinces and 696 individual price series.
          </p>

          <div className="my-5 grid grid-cols-2 gap-5 border-y border-border py-5 md:grid-cols-4">
            {[
              ["21", "Commodities"],
              ["34", "Provinces"],
              ["696", "Price series"],
              ["7", "Forecast horizons"],
            ].map(([value, label]) => (
              <div key={label}>
                <p className="text-2xl font-semibold">
                  {value}
                </p>

                <p className="mt-1 text-sm text-muted">
                  {label}
                </p>
              </div>
            ))}
          </div>

          <p className="text-sm leading-relaxed text-muted">
            Forecasts are generated for the next seven reporting
            periods rather than seven consecutive calendar days.
            Historical missing values are handled during data
            preparation, while forecast eligibility requires an
            observed price at the forecast origin.
          </p>
        </section>

        {/* Model selection */}
        <section className="overflow-hidden rounded-md border border-border bg-surface">
          <div className="p-6">
            <h2 className="text-lg font-semibold">
              Champion–Challenger framework
            </h2>

            <p className="mt-3 text-sm leading-relaxed text-muted">
              Multiple statistical, machine learning, and deep
              learning models were evaluated using chronological
              training, validation, and test splits.
            </p>

            <p className="mt-3 text-sm leading-relaxed text-muted">
              Naive Forecast was selected as the initial Champion
              because it achieved lower overall test MAE and RMSE
              than BiLSTM. BiLSTM remains the initial Challenger,
              allowing future performance to be monitored before
              a potential model promotion.
            </p>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full min-w-[480px] text-sm">
              <thead className="border-y border-border bg-[#f6f7f5] text-xs text-muted">
                <tr>
                  <th className="px-6 py-3 text-left">
                    Initial test evaluation
                  </th>
                  <th className="px-4 py-3 text-right">
                    MAE
                  </th>
                  <th className="px-4 py-3 text-right">
                    RMSE
                  </th>
                  <th className="px-6 py-3 text-right">
                    MAPE
                  </th>
                </tr>
              </thead>

              <tbody>
                <tr className="border-b border-border">
                  <td className="px-6 py-4 font-medium text-[#176b5b]">
                    Naive Forecast
                  </td>
                  <td className="px-4 py-4 text-right">
                    906.017
                  </td>
                  <td className="px-4 py-4 text-right">
                    2,996.566
                  </td>
                  <td className="px-6 py-4 text-right">
                    1.463%
                  </td>
                </tr>

                <tr>
                  <td className="px-6 py-4 font-medium">
                    BiLSTM
                  </td>
                  <td className="px-4 py-4 text-right">
                    917.120
                  </td>
                  <td className="px-4 py-4 text-right">
                    3,045.030
                  </td>
                  <td className="px-6 py-4 text-right">
                    1.458%
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <p className="border-t border-border p-6 text-xs leading-relaxed text-muted">
            Results are from the original held-out test evaluation
            across seven forecast horizons, not live production
            performance. Model roles may change following
            subsequent evaluation and promotion.
          </p>
        </section>

        {/* System architecture */}
        <section className="rounded-md border border-border bg-surface p-6">
          <h2 className="text-lg font-semibold">
            System architecture
          </h2>

          <p className="mt-2 text-sm text-muted">
            From historical data to published forecasts and
            continuous monitoring.
          </p>

          <div className="mx-auto mt-6 max-w-3xl">
            {[
              {
                title: "PIHPS Indonesia",
                description: "Historical commodity price exports",
              },
              {
                title: "Data pipeline",
                description: "Ingestion, validation, feature engineering · Python, DVC, Backblaze B2",
              },
              {
                title: "Model lifecycle",
                description: "Experiment tracking, model registry, evaluation and promotion · MLflow",
              },
              {
                title: "Batch forecasting & monitoring",
                description: "Published predictions and actual price observations · Supabase PostgreSQL",
              },
              {
                title: "Serving & visualization",
                description: "Read-only REST API · FastAPI, Next.js, TypeScript",
              },
            ].map((step, index) => (
              <div key={step.title}>
                {index > 0 && (
                  <div className="flex justify-center py-2">
                    <ArrowDown
                      size={17}
                      className="text-muted"
                    />
                  </div>
                )}

                <div className="rounded-md border border-border bg-[#f6f7f5] px-5 py-4">
                  <p className="font-medium">
                    {step.title}
                  </p>

                  <p className="mt-1 text-xs leading-relaxed text-muted">
                    {step.description}
                  </p>
                </div>
              </div>
            ))}
          </div>

          <p className="mt-5 text-center text-xs text-muted">
            GitHub Actions supports automation and CI/CD,
            with Docker used for backend containerization.
          </p>
        </section>

        {/* Limitations */}
        <section className="rounded-md border border-border bg-surface p-6">
          <h2 className="text-lg font-semibold">
            Limitations
          </h2>

          <ul className="mt-4 list-disc space-y-3 pl-5 text-sm leading-relaxed text-muted">
            <li>
              Missing or delayed price reports may reduce
              forecast availability.
            </li>

            <li>
              Forecast accuracy can only be measured after
              eligible actual observations become available.
            </li>

            <li>
              Unexpected supply disruptions, policy changes,
              and other external events may not be captured
              by historical price patterns.
            </li>

            <li>
              Stable data drift does not necessarily imply
              reliable forecasting performance.
            </li>
          </ul>

          <div className="mt-6 border-t border-border pt-5">
            <a
              href="https://github.com/yusranyuris/Commodity-Price-Forecasting"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 text-sm font-medium text-[#176b5b] hover:underline"
            >
              <ExternalLink size={17} />
              View source code and technical documentation
            </a>
          </div>
        </section>
      </div>
    </>
  );
}