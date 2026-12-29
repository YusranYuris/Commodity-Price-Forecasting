import type { Metadata } from "next";

import { PageHeader } from "@/components/layout/page-header";

export const metadata: Metadata = {
  title: "Forecast Explorer",
};

export default function ForecastPage() {
  return (
    <>
      <PageHeader
        title="Forecast Explorer"
        description="Explore historical commodity prices and forecasts for the next seven reporting periods."
      />

      <p className="text-sm text-muted">
        Forecast data has not been connected yet.
      </p>
    </>
  );
}