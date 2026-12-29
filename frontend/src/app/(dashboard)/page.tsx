import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = {
  title: "Market Overview",
};

export default function OverviewPage() {
  return (
    <>
      <PageHeader
        title="Market Overview"
        description="Monitor commodity prices, regional trends, and forecast availability across Indonesia."
      />

      <p className="text-sm text-muted">
        Market data has not been connected yet.
      </p>
    </>
  );
}