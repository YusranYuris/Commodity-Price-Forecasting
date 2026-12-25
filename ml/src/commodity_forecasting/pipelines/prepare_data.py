# Prepare provincial prices for modeling and export the national price series separately.
import argparse
import logging

from pathlib import Path
from itertools import zip_longest

import pandas as pd

from commodity_forecasting.config import (
    HISTORICAL_START_DATE,
    HISTORICAL_END_DATE
)

from commodity_forecasting.data.preparation import (
    load_raw_directory,
    validate_prices,
    clean_prices
)

logger = logging.getLogger(__name__)


# Compare CSV outputs in chunks to limit memory use during reference checks.
def compare_csv(
    actual_path: Path,
    reference_path: Path
) -> None:

    actual_chunks = pd.read_csv(
        actual_path,
        chunksize=50_000
    )

    reference_chunks = pd.read_csv(
        reference_path,
        chunksize=50_000
    )

    for actual, reference in zip_longest(
        actual_chunks,
        reference_chunks
    ):

        if actual is None or reference is None:
            raise ValueError("Dataset row count mismatch.")

        pd.testing.assert_frame_equal(
            actual.reset_index(drop=True),
            reference.reset_index(drop=True),
            check_dtype=False,
            check_exact=False,
            rtol=1e-8,
            atol=1e-7
        )

    logger.info(
        "Parity check passed: %s",
        actual_path.name
    )


# Validate and clean the provincial series, then write both price datasets.
def run_pipeline(
    raw_dir: Path,
    output_dir: Path,
    start_date=None,
    end_date=None,
    verify_against: Path | None = None
) -> None:

    logger.info("Loading raw data.")

    provincial, national = load_raw_directory(raw_dir)

    logger.info(
        "Provincial observations: %s",
        f"{len(provincial):,}"
    )

    logger.info("Validating dataset.")

    validate_prices(
        provincial,
        start_date=start_date,
        end_date=end_date
    )

    logger.info("Cleaning historical prices.")

    cleaned = clean_prices(provincial)

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    # Export cleaned provincial histories alongside the original national aggregates.
    cleaned_path = output_dir / "cleaned_prices.csv.gz"
    national_path = output_dir / "national_prices.csv.gz"

    cleaned.to_csv(
        cleaned_path,
        index=False
    )

    national.to_csv(
        national_path,
        index=False
    )

    logger.info(
        "Original missing prices: %s",
        f"{cleaned['price'].isna().sum():,}"
    )

    logger.info(
        "Imputed prices: %s",
        f"{cleaned['price_is_imputed'].sum():,}"
    )

    logger.info(
        "Remaining missing history: %s",
        f"{cleaned['price_history'].isna().sum():,}"
    )

    logger.info(
        "Potential anomalies: %s",
        f"{cleaned['potential_anomaly'].sum():,}"
    )

    logger.info(
        "Cleaned dataset shape: %s",
        cleaned.shape
    )

    if verify_against is not None:

        compare_csv(
            cleaned_path,
            verify_against / cleaned_path.name
        )

        compare_csv(
            national_path,
            verify_against / national_path.name
        )

    logger.info("Data preparation completed.")
    logger.info("Output directory: %s", output_dir)


def main():

    parser = argparse.ArgumentParser(
        description="Prepare historical commodity prices."
    )

    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path("data/raw")
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/processed")
    )

    parser.add_argument(
        "--start-date",
        default=HISTORICAL_START_DATE
    )

    parser.add_argument(
        "--end-date",
        default=HISTORICAL_END_DATE
    )

    parser.add_argument(
        "--verify-against",
        type=Path,
        default=None
    )

    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s"
    )

    run_pipeline(
        raw_dir=args.raw_dir,
        output_dir=args.output_dir,
        start_date=args.start_date,
        end_date=args.end_date,
        verify_against=args.verify_against
    )


if __name__ == "__main__":
    main()