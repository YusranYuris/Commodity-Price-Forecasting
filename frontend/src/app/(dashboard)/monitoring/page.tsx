import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = {
  title: "Model Monitoring",
};

export default function MonitoringPage() {
  return (
    <>
      <PageHeader
        title="Model Monitoring"
        description="Monitor model performance, data quality, and the Champion–Challenger framework."
      />

      <p className="text-sm text-muted">
        Monitoring data has not been connected yet.
      </p>
    </>
  );
}