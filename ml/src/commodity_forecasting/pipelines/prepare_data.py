# Prepare provincial prices for modeling and export national price series separately.

import argparse
import logging

from pathlib import Path
from itertools import zip_longest

import pandas as pd

from commodity_forecasting.config import (
    HISTORICAL_START_DATE,
    HISTORICAL_END_DATE,
)

from commodity_forecasting.data.preparation import (
    load_raw_directory,
    validate_prices,
    clean_prices,
)


logger = logging.getLogger(__name__)


# Compare CSV outputs in chunks to limit memory use.
def compare_csv(
    actual_path: Path,
    reference_path: Path,
) -> None:

    actual_chunks = pd.read_csv(
        actual_path,
        chunksize=50_000,
    )

    reference_chunks = pd.read_csv(
        reference_path,
        chunksize=50_000,
    )

    for actual, reference in zip_longest(
        actual_chunks,
        reference_chunks,
    ):

        if actual is None or reference is None:
            raise ValueError("Dataset row count mismatch.")

        pd.testing.assert_frame_equal(
            actual.reset_index(drop=True),
            reference.reset_index(drop=True),
            check_dtype=False,
            check_exact=False,
            rtol=1e-8,
            atol=1e-7,
        )

    logger.info(
        "Parity check passed: %s",
        actual_path.name,
    )


# Validate and clean the provincial series, then write both datasets.
def run_pipeline(
    raw_dir: Path,
    output_dir: Path,
    start_date=None,
    end_date=None,
    verify_against: Path | None = None,
) -> None:

    logger.info("Loading raw data.")

    provincial, national = load_raw_directory(raw_dir)

    logger.info(
        "Provincial observations: %s",
        f"{len(provincial):,}",
    )

    logger.info("Validating dataset.")

    if provincial.empty:
        raise ValueError("Empty provincial dataset.")

    # Dynamic datasets must retain the original historical cutoff.
    if end_date is None:

        historical_cutoff = pd.Timestamp(
            HISTORICAL_END_DATE
        )

        if historical_cutoff not in set(provincial["date"]):
            raise ValueError(
                "Historical cutoff is missing from the dataset."
            )

    effective_end = (
        provincial["date"].max()
        if end_date is None
        else pd.Timestamp(end_date)
    )

    logger.info(
        "Dataset date range: %s to %s",
        provincial["date"].min().date(),
        effective_end.date(),
    )

    validate_prices(
        provincial,
        start_date=start_date,
        end_date=effective_end,
    )

    # National totals must cover the same reporting dates.
    validate_prices(
        national,
        start_date=start_date,
        end_date=effective_end,
    )

    if set(provincial["date"]) != set(national["date"]):
        raise ValueError(
            "National and provincial reporting dates differ."
        )

    logger.info("Cleaning historical prices.")

    cleaned = clean_prices(provincial)

    output_dir.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Export the cleaned histories and original national aggregates.
    cleaned_path = output_dir / "cleaned_prices.csv.gz"
    national_path = output_dir / "national_prices.csv.gz"

    cleaned.to_csv(
        cleaned_path,
        index=False,
    )

    national.to_csv(
        national_path,
        index=False,
    )

    logger.info(
        "Original missing prices: %s",
        f"{cleaned['price'].isna().sum():,}",
    )

    logger.info(
        "Imputed prices: %s",
        f"{cleaned['price_is_imputed'].sum():,}",
    )

    logger.info(
        "Remaining missing history: %s",
        f"{cleaned['price_history'].isna().sum():,}",
    )

    logger.info(
        "Potential anomalies: %s",
        f"{cleaned['potential_anomaly'].sum():,}",
    )

    logger.info(
        "Cleaned dataset shape: %s",
        cleaned.shape,
    )

    if verify_against is not None:

        compare_csv(
            cleaned_path,
            verify_against / cleaned_path.name,
        )

        compare_csv(
            national_path,
            verify_against / national_path.name,
        )

    logger.info("Data preparation completed.")
    logger.info("Output directory: %s", output_dir)


def main():

    parser = argparse.ArgumentParser(
        description="Prepare commodity prices."
    )

    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path("data/raw"),
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed"),
    )

    parser.add_argument(
        "--start-date",
        default=HISTORICAL_START_DATE,
    )

    # Keep historical mode as the default and allow dynamic updates.
    end_options = parser.add_mutually_exclusive_group()

    end_options.add_argument(
        "--end-date",
        default=HISTORICAL_END_DATE,
    )

    end_options.add_argument(
        "--dynamic-end",
        action="store_true",
        help="Use the last reporting date in the raw exports.",
    )

    parser.add_argument(
        "--verify-against",
        type=Path,
        default=None,
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    run_pipeline(
        raw_dir=args.raw_dir,
        output_dir=args.output_dir,
        start_date=args.start_date,
        end_date=None if args.dynamic_end else args.end_date,
        verify_against=args.verify_against,
    )


if __name__ == "__main__":
    main()