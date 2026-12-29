"use client";

import { useState, useTransition } from "react";
import type { FormEvent } from "react";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";

import { formatCommodityName } from "@/lib/formatters";

import {
  HISTORY_PERIODS,
  resolveHistoryPeriods,
} from "@/lib/forecast";

import type {
  ForecastSeriesOption,
  HistoryPeriods,
} from "@/lib/forecast";

export function ForecastSelector({
  options,
  selected,
  initialPeriods,
}: ForecastSelectorProps) {
  const router = useRouter();

  const [selection, setSelection] = useState(selected);
  const [periods, setPeriods] = useState(initialPeriods);
  const [isPending, startTransition] = useTransition();

  const commodities = [
    ...new Set(options.map((item) => item.commodity)),
  ].sort();

  const provinces = options
    .filter(
      (item) => item.commodity === selection.commodity,
    )
    .sort((a, b) =>
      a.province.localeCompare(b.province, "id"),
    );

  const isUnchanged =
    selection.series_id === selected.series_id &&
    periods === initialPeriods;

  function changeCommodity(commodity: string) {
    const candidates = options.filter(
      (item) => item.commodity === commodity,
    );

    const nextSelection =
      candidates.find(
        (item) => item.province === selection.province,
      ) ??
      candidates.find(
        (item) => item.forecast_eligible === true,
      ) ??
      candidates[0];

    if (nextSelection) {
      setSelection(nextSelection);
    }
  }

  function changeProvince(seriesId: number) {
    const nextSelection = provinces.find(
      (item) => item.series_id === seriesId,
    );

    if (nextSelection) {
      setSelection(nextSelection);
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();

    startTransition(() => {
      router.push(
        `/forecast?seriesId=${selection.series_id}&periods=${periods}`,
      );
    });
  }

  return (
    <section className="rounded-md border border-border bg-surface p-5">
      <form onSubmit={handleSubmit}>
        <fieldset
          disabled={isPending}
          className="grid items-end gap-4 sm:grid-cols-2 xl:grid-cols-[1.4fr_1.2fr_1fr_auto]"
        >
          <label className="min-w-0 space-y-1.5">
            <span className="text-xs font-medium text-muted">
              Commodity
            </span>

            <select
              value={selection.commodity}
              onChange={(event) =>
                changeCommodity(event.target.value)
              }
              className={SELECT_CLASS}
            >
              {commodities.map((commodity) => (
                <option
                  key={commodity}
                  value={commodity}
                >
                  {formatCommodityName(commodity)}
                </option>
              ))}
            </select>
          </label>

          <label className="min-w-0 space-y-1.5">
            <span className="text-xs font-medium text-muted">
              Province
            </span>

            <select
              value={selection.series_id}
              onChange={(event) =>
                changeProvince(Number(event.target.value))
              }
              className={SELECT_CLASS}
            >
              {provinces.map((item) => (
                <option
                  key={item.series_id}
                  value={item.series_id}
                >
                  {item.province}
                  {item.forecast_eligible === false
                    ? " — forecast unavailable"
                    : ""}
                </option>
              ))}
            </select>
          </label>

          <label className="min-w-0 space-y-1.5">
            <span className="text-xs font-medium text-muted">
              Price history
            </span>

            <select
              value={periods}
              onChange={(event) =>
                setPeriods(
                  resolveHistoryPeriods(event.target.value),
                )
              }
              className={SELECT_CLASS}
            >
              {HISTORY_PERIODS.map((value) => (
                <option key={value} value={value}>
                  {value} reporting periods
                </option>
              ))}
            </select>
          </label>

          <button
            type="submit"
            disabled={isUnchanged || isPending}
            className="inline-flex h-10 items-center justify-center gap-2 rounded-md bg-brand px-4 text-sm font-medium whitespace-nowrap text-white hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isPending ? "Loading..." : "View series"}
            <ArrowRight size={16} />
          </button>
        </fieldset>
      </form>
    </section>
  );
}

interface ForecastSelectorProps {
  options: ForecastSeriesOption[];
  selected: ForecastSeriesOption;
  initialPeriods: HistoryPeriods;
}

const SELECT_CLASS =
  "h-10 w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground";