import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";
import { ModelSummary } from "@/components/monitoring/model-summary";
import { ForecastPerformance } from "@/components/monitoring/forecast-performance";
import { getModelMonitoring } from "@/lib/api/client";
import { DataQuality } from "@/components/monitoring/data-quality";
import { DataDrift } from "@/components/monitoring/data-drift";

export const metadata: Metadata = {
  title: "Model Monitoring",
};

export const dynamic = "force-dynamic";

export default async function MonitoringPage() {
  const monitoring = await getModelMonitoring();

  return (
    <>
      <PageHeader
        title="Model Monitoring"
        description="Monitor model performance, reporting quality, and data drift."
      />

      <div className="mt-7 space-y-6">
        <ModelSummary run={monitoring.latest_run} />

        <ForecastPerformance
          runs={monitoring.runs}
          metrics={monitoring.metrics}
        />
        
        <DataQuality quality={monitoring.data_quality} />

        <DataDrift drift={monitoring.drift} />
      </div>
    </>
  );
}