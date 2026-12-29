import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = {
  title: "Methodology",
};

export default function MethodologyPage() {
  return (
    <>
      <PageHeader
        title="About & Methodology"
        description="Understand the forecasting methodology, data pipeline, and MLOps architecture behind the platform."
      />
    </>
  );
}