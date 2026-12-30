# Validate and apply a complete PIHPS update as a single pipeline.

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys

from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from commodity_forecasting.config import COMMODITY_CATEGORIES
from commodity_forecasting.data.ingestion import (
    build_ingestion_preview,
    read_export,
)


RAW = Path("data/raw")
SOURCES = Path("data/source_snapshots")
WORK = Path("data/incoming")

METADATA = [
    Path("data/raw.dvc"),
    Path("data/source_snapshots.dvc"),
    Path("dvc.lock"),
]


# Run an external command and stop if it fails.
def run(*command):
    print("\n>", " ".join(map(str, command)), flush=True)

    subprocess.run(
        list(map(str, command)),
        check=True,
    )


def check_dvc_status(*options):
    result = subprocess.check_output(
        ["dvc", "status", "--json", *options],
        text=True,
    )

    if json.loads(result):
        raise RuntimeError(f"DVC is not in sync: {result}")


# Require a committed and reproducible starting snapshot.
def check_baseline(push):

    for path in METADATA:
        run(
            "git",
            "cat-file",
            "-e",
            f"HEAD:{path.as_posix()}",
        )

    run(
        "git",
        "diff",
        "--quiet",
        "HEAD",
        "--",
        *[path.as_posix() for path in METADATA],
    )

    check_dvc_status()

    if push:
        check_dvc_status("-c", "-r", "b2")


# Only accept complete batches with one export per commodity.
def get_incoming_files(directory):
    files = {}

    for path in sorted(directory.glob("*.xlsx")):

        if path.name.startswith("~$"):
            continue

        commodity = path.stem.removesuffix("_incoming")

        if (
            commodity not in COMMODITY_CATEGORIES
            or commodity in files
        ):
            raise ValueError(
                f"Unknown or duplicate commodity: {commodity}"
            )

        files[commodity] = path

    missing = set(COMMODITY_CATEGORIES) - set(files)

    if missing:
        raise ValueError(
            f"Incomplete batch: {sorted(missing)}"
        )

    return files


# Preserve the original exports and verify their recorded hashes.
def stage_archive(directory, files, summary, preview):

    exports = directory / "exports"
    audit = directory / "audit"

    exports.mkdir(parents=True)
    audit.mkdir()

    hashes = summary.set_index("commodity")["source_sha256"]

    for commodity, source in files.items():

        target = exports / source.name

        shutil.copy2(source, target)

        actual_hash = hashlib.sha256(
            target.read_bytes()
        ).hexdigest()

        if actual_hash != hashes[commodity]:
            raise ValueError(
                f"Incoming file changed: {source.name}"
            )

    for name in (
        "ingestion_summary.csv",
        "incoming_coverage.csv",
        "ingestion_changes.csv",
    ):
        shutil.copy2(
            preview / name,
            audit / name,
        )


# Replace the raw directory only after preparing a recovery backup.
def apply_update(
    batch_id,
    preview,
    files,
    summary,
    workdir,
    push,
):

    archive = SOURCES / batch_id
    backup = WORK / "_backup" / f"update-{batch_id}"

    next_raw = workdir / "next_raw"
    next_archive = workdir / "next_archive"

    if archive.exists() or backup.exists():
        raise FileExistsError(
            "Batch archive or backup already exists."
        )

    next_raw.mkdir()

    for commodity in COMMODITY_CATEGORIES:
        shutil.copy2(
            preview / f"{commodity}.xlsx",
            next_raw,
        )

    stage_archive(
        next_archive,
        files,
        summary,
        preview,
    )

    # Save the old DVC pointers and pipeline lock.
    backup.mkdir(parents=True)

    for path in METADATA:
        shutil.copy2(
            path,
            backup / path.name,
        )

    SOURCES.mkdir(
        parents=True,
        exist_ok=True,
    )

    RAW.rename(backup / "raw")

    try:
        next_raw.rename(RAW)
        next_archive.rename(archive)

    except Exception:

        if RAW.exists():
            RAW.rename(next_raw)

        (backup / "raw").rename(RAW)

        raise

    # Update DVC and reproduce the existing data pipeline.
    try:
        run("dvc", "add", RAW, SOURCES)
        run("dvc", "repro", "build_dataset")

        check_dvc_status()

        if push:
            run("dvc", "push", "-r", "b2")
            check_dvc_status("-c", "-r", "b2")

    except Exception:
        print(
            f"Update interrupted. Recovery backup: {backup}"
        )
        print(
            "Do not commit or push until the failure is reviewed."
        )
        raise

    print("\nDATASET UPDATE COMPLETED")
    print(f"Source archive: {archive}")
    print(f"Recovery backup: {backup}")
    print("Review and commit the DVC metadata manually.")


def main():

    parser = argparse.ArgumentParser(
        description="Update PIHPS dataset."
    )

    parser.add_argument(
        "--incoming-dir",
        type=Path,
        required=True,
    )

    parser.add_argument("--batch-id")

    parser.add_argument(
        "--base-raw-dir",
        type=Path,
        default=RAW,
    )

    parser.add_argument(
        "--apply",
        action="store_true",
    )

    parser.add_argument(
        "--push",
        action="store_true",
    )

    args = parser.parse_args()

    batch_id = args.batch_id or args.incoming_dir.name

    if not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}",
        batch_id,
    ):
        parser.error("Invalid batch ID.")

    if args.push and not args.apply:
        parser.error("--push requires --apply.")

    if (
        args.apply
        and args.base_raw_dir.resolve() != RAW.resolve()
    ):
        parser.error(
            "--apply requires the canonical raw directory."
        )

    if not (
        Path("dvc.yaml").is_file()
        and RAW.is_dir()
    ):
        parser.error("Run from the project root.")

    files = get_incoming_files(args.incoming_dir)

    if args.apply:
        check_baseline(args.push)

    WORK.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Temporary outputs prevent unvalidated data from reaching production.
    with TemporaryDirectory(
        prefix="update-",
        dir=WORK,
    ) as temp:

        workdir = Path(temp)

        preview = workdir / "raw_preview"
        processed = workdir / "processed_preview"

        summary = build_ingestion_preview(
            raw_dir=args.base_raw_dir,
            incoming_dir=args.incoming_dir,
            output_dir=preview,
            commodities=COMMODITY_CATEGORIES,
        )

        print(
            summary.drop(
                columns="source_sha256"
            ).to_string(index=False)
        )

        changes = summary[
            ["new_periods", "revisions", "filled_gaps"]
        ].to_numpy().sum()

        if changes == 0:
            print("\nNO CHANGES: dataset already up to date.")
            return

        # Reject new reporting dates with no observed provincial prices.
        sample = next(iter(COMMODITY_CATEGORIES)) + ".xlsx"

        _, old = read_export(
            args.base_raw_dir / sample
        )

        _, merged = read_export(
            preview / sample
        )

        new_dates = merged.columns.difference(
            old.columns
        )

        coverage = pd.read_csv(
            preview / "incoming_coverage.csv",
            parse_dates=["date"],
        )

        observed = coverage.groupby("date")["observed"].sum()

        if (
            len(new_dates)
            and not observed.reindex(new_dates).gt(0).all()
        ):
            raise ValueError(
                "A new reporting date has no observed prices."
            )

        # Validate the updated snapshots using the existing pipelines.
        run(
            sys.executable,
            "-m",
            "commodity_forecasting.pipelines.data.prepare_data",
            "--raw-dir",
            preview,
            "--output-dir",
            processed,
            "--dynamic-end",
        )

        run(
            sys.executable,
            "-m",
            "commodity_forecasting.pipelines.data.build_dataset",
            "--input",
            processed / "cleaned_prices.csv.gz",
            "--output-dir",
            processed,
        )

        if not args.apply:
            print("\nDRY RUN PASSED. Canonical data unchanged.")
            return

        check_baseline(args.push)

        apply_update(
            batch_id,
            preview,
            files,
            summary,
            workdir,
            args.push,
        )


if __name__ == "__main__":
    main()