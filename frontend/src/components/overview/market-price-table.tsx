"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  Search,
} from "lucide-react";

import type { MarketPrice } from "@/lib/api/schemas";
import {
  formatCommodityName,
  formatCount,
  formatPercent,
  formatPrice,
  formatReportingDate,
} from "@/lib/formatters";
import {
  DEFAULT_MARKET_FILTERS,
  filterMarketPrices,
} from "@/lib/market-prices";
import type { MarketFilters } from "@/lib/market-prices";

export function MarketPriceTable({
  prices,
  latestDate,
}: MarketPriceTableProps) {
  const [filters, setFilters] = useState<MarketFilters>(
    DEFAULT_MARKET_FILTERS,
  );

  const [page, setPage] = useState(1);

  const commodities = useMemo(
    () =>
      [...new Set(prices.map((item) => item.commodity))].sort(),
    [prices],
  );

  const provinces = useMemo(
    () =>
      [...new Set(prices.map((item) => item.province))].sort(),
    [prices],
  );

  const filteredPrices = useMemo(
    () => filterMarketPrices(prices, filters),
    [prices, filters],
  );

  const totalPages = Math.max(
    1,
    Math.ceil(filteredPrices.length / PAGE_SIZE),
  );

  const currentPage = Math.min(page, totalPages);
  const start = (currentPage - 1) * PAGE_SIZE;

  const visiblePrices = filteredPrices.slice(
    start,
    start + PAGE_SIZE,
  );

  function updateFilters(patch: Partial<MarketFilters>) {
    setFilters((previous) => ({
      ...previous,
      ...patch,
    }));

    setPage(1);
  }

  function resetFilters() {
    setFilters(DEFAULT_MARKET_FILTERS);
    setPage(1);
  }

  return (
    <section className="min-w-0 rounded-md border border-border bg-surface">
      <div className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="font-semibold">Commodity prices</h2>

            <p className="mt-1 text-sm text-muted">
              Latest observed prices across provinces
            </p>
          </div>

          <button
            type="button"
            onClick={resetFilters}
            className="text-sm font-medium text-brand hover:text-brand-hover"
          >
            Reset filters
          </button>
        </div>

        <div className="mt-5 grid gap-3 sm:grid-cols-2 xl:grid-cols-[1.5fr_repeat(4,minmax(0,1fr))]">
          <label className="min-w-0 space-y-1.5">
            <span className="text-xs font-medium text-muted">
              Search
            </span>

            <div className="relative">
              <Search
                size={16}
                className="absolute top-3 left-3 text-muted"
                aria-hidden="true"
              />

              <input
                type="search"
                value={filters.search}
                onChange={(event) =>
                  updateFilters({ search: event.target.value })
                }
                placeholder="Search prices"
                className={`${CONTROL_CLASS} pl-9`}
              />
            </div>
          </label>

          <FilterSelect
            label="Commodity"
            value={filters.commodity}
            options={[
              { value: "all", label: "All commodities" },
              ...commodities.map((commodity) => ({
                value: commodity,
                label: formatCommodityName(commodity),
              })),
            ]}
            onChange={(commodity) => updateFilters({ commodity })}
          />

          <FilterSelect
            label="Province"
            value={filters.province}
            options={[
              { value: "all", label: "All provinces" },
              ...provinces.map((province) => ({
                value: province,
                label: province,
              })),
            ]}
            onChange={(province) => updateFilters({ province })}
          />

          <FilterSelect
            label="Forecast status"
            value={filters.availability}
            options={[
              { value: "all", label: "All statuses" },
              { value: "available", label: "Available" },
              { value: "unavailable", label: "Unavailable" },
              { value: "not_recorded", label: "Not recorded" },
            ]}
            onChange={(value) =>
              updateFilters({
                availability: value as MarketFilters["availability"],
              })
            }
          />

          <FilterSelect
            label="Sort by"
            value={filters.sort}
            options={[
              { value: "commodity", label: "Commodity A–Z" },
              { value: "price_high", label: "Highest price" },
              { value: "price_low", label: "Lowest price" },
              { value: "change_high", label: "Largest increase" },
              { value: "change_low", label: "Largest decrease" },
            ]}
            onChange={(value) =>
              updateFilters({
                sort: value as MarketFilters["sort"],
              })
            }
          />
        </div>
      </div>

      <div className="overflow-x-auto border-t border-border">
        <table className="w-full min-w-[840px] text-left text-sm">
          <caption className="sr-only">
            Commodity prices and forecast availability
          </caption>

          <thead className="border-b border-border bg-background text-xs font-medium text-muted">
            <tr>
              <th scope="col" className="px-5 py-3">
                Commodity
              </th>

              <th scope="col" className="px-4 py-3">
                Province
              </th>

              <th scope="col" className="px-4 py-3 text-right">
                Last observed price
              </th>

              <th scope="col" className="px-4 py-3 text-right">
                Period change
              </th>

              <th scope="col" className="px-4 py-3">
                Forecast
              </th>

              <th scope="col" className="px-5 py-3">
                <span className="sr-only">Action</span>
              </th>
            </tr>
          </thead>

          <tbody className="divide-y divide-border">
            {visiblePrices.map((item) => (
              <MarketPriceRow
                key={item.series_id}
                item={item}
                latestDate={latestDate}
              />
            ))}

            {visiblePrices.length === 0 && (
              <tr>
                <td
                  colSpan={6}
                  className="px-5 py-12 text-center text-muted"
                >
                  No price series match your filters.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border px-5 py-4">
        <p
          aria-live="polite"
          className="text-xs text-muted"
        >
          Showing{" "}
          {filteredPrices.length > 0 ? start + 1 : 0}–
          {Math.min(start + PAGE_SIZE, filteredPrices.length)} of{" "}
          {formatCount(filteredPrices.length)} series
        </p>

        <div className="flex items-center gap-3">
          <button
            type="button"
            aria-label="Previous page"
            disabled={currentPage === 1}
            onClick={() => setPage(currentPage - 1)}
            className={PAGINATION_CLASS}
          >
            <ChevronLeft size={16} />
          </button>

          <span className="text-sm tabular-nums text-muted">
            {currentPage} / {totalPages}
          </span>

          <button
            type="button"
            aria-label="Next page"
            disabled={currentPage >= totalPages}
            onClick={() => setPage(currentPage + 1)}
            className={PAGINATION_CLASS}
          >
            <ChevronRight size={16} />
          </button>
        </div>
      </div>

      <p className="border-t border-border px-5 py-3 text-xs leading-relaxed text-muted">
        Period change compares the two latest reporting periods
        when both prices are available. Forecast status refers
        to the latest published forecast run.
      </p>
    </section>
  );
}

function MarketPriceRow({
  item,
  latestDate,
}: MarketPriceRowProps) {
  const isOlderPrice =
    item.last_observed_date !== null &&
    latestDate !== null &&
    item.last_observed_date !== latestDate;

  return (
    <tr className="transition-colors hover:bg-background">
      <td className="px-5 py-3.5 font-medium">
        {formatCommodityName(item.commodity)}
      </td>

      <td className="px-4 py-3.5 text-muted">
        {item.province}
      </td>

      <td className="px-4 py-3.5 text-right whitespace-nowrap">
        <div className="font-medium tabular-nums">
          {formatPrice(item.last_observed_price)}

          {item.last_observed_price !== null && item.unit && (
            <span className="ml-1 text-xs font-normal text-muted">
              /{item.unit}
            </span>
          )}
        </div>

        {item.last_observed_date && (
          <div className="mt-1 text-xs text-muted">
            {isOlderPrice ? "Last report: " : ""}
            {formatReportingDate(item.last_observed_date)}
          </div>
        )}
      </td>

      <td className="px-4 py-3.5 text-right tabular-nums">
        {formatPercent(item.price_change_pct, true)}
      </td>

      <td className="px-4 py-3.5">
        <ForecastStatus eligible={item.forecast_eligible} />
      </td>

      <td className="px-5 py-3.5">
        <Link
          href={`/forecast?seriesId=${item.series_id}`}
          aria-label={`View forecast for ${formatCommodityName(
            item.commodity,
          )} in ${item.province}`}
          className="inline-flex items-center gap-1 font-medium text-brand hover:text-brand-hover"
        >
          View
          <ArrowUpRight size={14} />
        </Link>
      </td>
    </tr>
  );
}

function ForecastStatus({ eligible }: ForecastStatusProps) {
  const status =
    eligible === true
      ? { label: "Available", color: "bg-success" }
      : eligible === false
        ? { label: "Unavailable", color: "bg-warning" }
        : { label: "Not recorded", color: "bg-muted" };

  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap text-xs text-muted">
      <span
        aria-hidden="true"
        className={`size-1.5 rounded-full ${status.color}`}
      />

      {status.label}
    </span>
  );
}

function FilterSelect({
  label,
  value,
  options,
  onChange,
}: FilterSelectProps) {
  return (
    <label className="min-w-0 space-y-1.5">
      <span className="text-xs font-medium text-muted">
        {label}
      </span>

      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={CONTROL_CLASS}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

interface MarketPriceTableProps {
  prices: MarketPrice[];
  latestDate: string | null;
}

interface MarketPriceRowProps {
  item: MarketPrice;
  latestDate: string | null;
}

interface ForecastStatusProps {
  eligible: boolean | null;
}

interface FilterSelectProps {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}

const PAGE_SIZE = 10;

const CONTROL_CLASS =
  "h-10 w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground";

const PAGINATION_CLASS =
  "flex size-8 items-center justify-center rounded-md border border-border hover:bg-background disabled:opacity-40 disabled:cursor-not-allowed";