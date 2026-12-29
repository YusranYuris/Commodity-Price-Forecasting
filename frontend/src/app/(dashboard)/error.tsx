"use client";

import { useEffect } from "react";
import { AlertCircle } from "lucide-react";

export default function DashboardError({
  error,
}: DashboardErrorProps) {
  useEffect(() => {
    console.error("Dashboard request failed.", error);
  }, [error]);

  return (
    <div
      role="alert"
      className="rounded-md border border-border bg-surface p-8"
    >
      <AlertCircle size={24} className="text-danger" />

      <h2 className="mt-4 text-lg font-semibold">
        Unable to load data
      </h2>

      <p className="mt-2 text-sm text-muted">
        The requested data could not be loaded. Please try again
        in a moment.
      </p>

      <button
        type="button"
        onClick={() => window.location.reload()}
        className="mt-5 rounded-md bg-brand px-4 py-2 text-sm font-medium text-white hover:bg-brand-hover"
      >
        Try again
      </button>
    </div>
  );
}

interface DashboardErrorProps {
  error: Error & { digest?: string };
}