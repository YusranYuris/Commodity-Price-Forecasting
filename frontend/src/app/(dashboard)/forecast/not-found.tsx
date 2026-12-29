import Link from "next/link";
import { ArrowLeft, SearchX } from "lucide-react";

export default function ForecastNotFound() {
  return (
    <section className="rounded-md border border-border bg-surface p-8">
      <SearchX
        size={28}
        strokeWidth={1.6}
        className="text-muted"
      />

      <h1 className="mt-4 text-xl font-semibold">
        Price series not found
      </h1>

      <p className="mt-2 text-sm leading-relaxed text-muted">
        The requested commodity and province combination
        is not available in the dataset.
      </p>

      <Link
        href="/forecast"
        className="mt-6 inline-flex items-center gap-2 rounded-md bg-brand px-4 py-2.5 text-sm font-medium text-white hover:bg-brand-hover"
      >
        <ArrowLeft size={16} />
        Back to Forecast Explorer
      </Link>
    </section>
  );
}