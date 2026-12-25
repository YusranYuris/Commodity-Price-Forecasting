# Merge PIHPS exports into versionable snapshots without changing the raw files.

import hashlib
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook, Workbook


NATIONAL = "Semua Provinsi"
MISSING = {"", "-", "–", "—"}

PRICE_PATTERN = re.compile(
    r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
)


# Parse the original PIHPS date and price formats.
def parse_date(value):
    if isinstance(value, (date, datetime)):
        return pd.Timestamp(value).normalize()

    return pd.to_datetime(
        str(value).replace(" ", ""),
        format="%d/%m/%Y",
        errors="raise",
    )


def parse_price(value):
    if value is None or str(value).strip() in MISSING:
        return None

    value = str(value).strip()

    if not PRICE_PATTERN.fullmatch(value):
        raise ValueError(f"Invalid price: {value}")

    price = float(value.replace(",", ""))

    if not 0 < price < float("inf"):
        raise ValueError(f"Invalid price: {value}")

    return price


# Read the full sheet because PIHPS may write incorrect sheet dimensions.
def read_export(path):
    workbook = load_workbook(
        path,
        data_only=True,
        read_only=False,
    )

    try:
        if len(workbook.sheetnames) != 1:
            raise ValueError(f"Expected one sheet: {path.name}")

        rows = list(workbook.active.values)

    finally:
        workbook.close()

    header = rows[0]

    if header[:2] != ("No", "Komoditas (Rp)") or len(header) < 3:
        raise ValueError(f"Invalid header: {path.name}")

    dates = [parse_date(value) for value in header[2:]]

    if len(dates) != len(set(dates)):
        raise ValueError(f"Duplicate dates: {path.name}")

    numbers = {}
    records = {}

    for number, province, *values in rows[1:]:
        if province is None:
            raise ValueError(f"Missing province: {path.name}")

        province = str(province).strip()

        if not province or province in records:
            raise ValueError(f"Invalid or duplicate province: {province}")

        numbers[province] = number
        records[province] = [
            parse_price(value) for value in values
        ]

    if NATIONAL not in records or len(records) < 2:
        raise ValueError(
            f"Missing national or provincial rows: {path.name}"
        )

    prices = pd.DataFrame.from_dict(
        records,
        orient="index",
        columns=dates,
        dtype="float64",
    ).sort_index(axis=1)

    return numbers, prices


# Retain valid historical observations and record source corrections.
def merge_exports(old, incoming):
    if set(old.index) != set(incoming.index):
        raise ValueError(
            "Province coverage changed. Verify the source filters."
        )

    overlap = old.columns.intersection(incoming.columns)
    new_dates = incoming.columns.difference(old.columns)

    if any(day <= old.columns.max() for day in new_dates):
        raise ValueError(
            "Unexpected reporting date inside historical period."
        )

    if len(new_dates) and old.columns.max() not in overlap:
        raise ValueError(
            "Incoming export must overlap the latest historical date."
        )

    merged = old.reindex(
        columns=old.columns.union(incoming.columns).sort_values()
    )

    changes = []

    for province in old.index:
        for day in incoming.columns:

            previous = merged.at[province, day]
            current = incoming.at[province, day]

            if pd.isna(current):
                continue

            if pd.isna(previous):
                action = (
                    "new_observation"
                    if day in new_dates
                    else "filled_gap"
                )

            elif previous != current:
                action = "revision"

            else:
                continue

            merged.at[province, day] = current

            changes.append({
                "province": province,
                "date": day.strftime("%Y-%m-%d"),
                "old_price": (
                    None if pd.isna(previous) else float(previous)
                ),
                "new_price": float(current),
                "action": action,
            })

    return merged, changes, new_dates


# Export the merged snapshot using the original column layout.
def write_export(path, numbers, prices):
    workbook = Workbook()
    sheet = workbook.active

    sheet.append([
        "No",
        "Komoditas (Rp)",
        *[
            day.strftime("%d/ %m/ %Y")
            for day in prices.columns
        ],
    ])

    for province, row in prices.iterrows():
        values = [
            "-" if pd.isna(value) else float(value)
            for value in row
        ]

        sheet.append([
            numbers[province],
            province,
            *values,
        ])

    workbook.save(path)
    workbook.close()


# Build a preview without overwriting the canonical raw directory.
def build_ingestion_preview(
    raw_dir,
    incoming_dir,
    output_dir,
    commodities,
):
    raw_dir = Path(raw_dir)
    incoming_dir = Path(incoming_dir)
    output_dir = Path(output_dir)

    if (
        output_dir.exists()
        or output_dir.resolve().is_relative_to(raw_dir.resolve())
    ):
        raise ValueError(
            "Use a new preview directory outside data/raw."
        )

    files = sorted(
        path
        for path in incoming_dir.glob("*.xlsx")
        if not path.name.startswith("~$")
    )

    if not files:
        raise ValueError("No incoming Excel files found.")

    prepared = {}
    all_changes = []
    summaries = []
    coverage = []

    for path in files:
        commodity = path.stem.removesuffix("_incoming")

        if commodity not in commodities or commodity in prepared:
            raise ValueError(
                f"Unknown or duplicated commodity: {commodity}"
            )

        source = raw_dir / f"{commodity}.xlsx"

        numbers, old = read_export(source)
        _, incoming = read_export(path)

        # Handle previously verified gaps in provincial coverage.
        known_missing = {
            "cabai_merah_besar": {"Maluku"},
            "cabai_rawit_hijau": {"Papua Barat"},
        }

        missing_provinces = set(old.index) - set(incoming.index)
        new_provinces = set(incoming.index) - set(old.index)

        unexpected_missing = (
            missing_provinces
            - known_missing.get(commodity, set())
        )

        if unexpected_missing or new_provinces:
            raise ValueError(
                f"Unexpected province coverage change for {commodity}. "
                f"Missing: {sorted(unexpected_missing)}. "
                f"New: {sorted(new_provinces)}."
            )

        # Preserve historical provinces even when omitted by PIHPS.
        incoming = incoming.reindex(old.index)

        merged, changes, new_dates = merge_exports(
            old,
            incoming,
        )

        prepared[commodity] = (numbers, merged)

        all_changes.extend(
            {"commodity": commodity, **change}
            for change in changes
        )

        summaries.append({
            "commodity": commodity,
            "old_periods": len(old.columns),
            "new_periods": len(new_dates),
            "total_periods": len(merged.columns),
            "revisions": sum(
                change["action"] == "revision"
                for change in changes
            ),
            "filled_gaps": sum(
                change["action"] == "filled_gap"
                for change in changes
            ),
            "omitted_provinces": ", ".join(
                sorted(missing_provinces)
            ),
            "source_sha256": hashlib.sha256(
                path.read_bytes()
            ).hexdigest(),
        })

        # Measure incoming coverage without the national aggregate.
        provincial = incoming.drop(index=NATIONAL)

        for day in incoming.columns:
            observed = int(
                provincial[day].notna().sum()
            )

            coverage.append({
                "commodity": commodity,
                "date": day.strftime("%Y-%m-%d"),
                "provinces": len(provincial),
                "observed": observed,
                "missing": len(provincial) - observed,
                "observed_pct": round(
                    100 * observed / len(provincial), 2
                ),
            })

    # Check reporting dates across the merged commodity files.
    snapshots = list(prepared.values())

    if any(
        not prices.columns.equals(snapshots[0][1].columns)
        for _, prices in snapshots
    ):
        raise ValueError(
            "Merged reporting dates differ across commodities."
        )

    output_dir.mkdir(parents=True)

    for commodity, (numbers, prices) in prepared.items():

        write_export(
            output_dir / f"{commodity}.xlsx",
            numbers,
            prices,
        )

    # Save the ingestion audit reports.
    summary = pd.DataFrame(summaries)

    summary.to_csv(
        output_dir / "ingestion_summary.csv",
        index=False,
    )

    pd.DataFrame(coverage).to_csv(
        output_dir / "incoming_coverage.csv",
        index=False,
    )

    pd.DataFrame(
        all_changes,
        columns=[
            "commodity",
            "province",
            "date",
            "old_price",
            "new_price",
            "action",
        ],
    ).to_csv(
        output_dir / "ingestion_changes.csv",
        index=False,
    )

    return summary