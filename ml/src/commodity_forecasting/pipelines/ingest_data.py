# Command-line entry point for the PIHPS ingestion pipeline.

import argparse
from pathlib import Path

from commodity_forecasting.config import COMMODITY_CATEGORIES
from commodity_forecasting.data.ingestion import build_ingestion_preview


def main():
    parser = argparse.ArgumentParser(
        description="Merge incoming PIHPS price exports."
    )

    parser.add_argument(
        "--raw-dir",
        type=Path,
        default=Path("data/raw"),
    )

    parser.add_argument(
        "--incoming-dir",
        type=Path,
        required=True,
    )

    parser.add_argument(
        "--output-dir",
        type=Path,
        required=True,
    )

    args = parser.parse_args()

    summary = build_ingestion_preview(
        raw_dir=args.raw_dir,
        incoming_dir=args.incoming_dir,
        output_dir=args.output_dir,
        commodities=COMMODITY_CATEGORIES,
    )

    print("\nINGESTION PREVIEW COMPLETED")
    print("=" * 70)

    print(
        summary.drop(
            columns=["source_sha256"]
        ).to_string(index=False)
    )

    print(f"\nProcessed commodities: {len(summary)}")
    print(f"Output directory: {args.output_dir.resolve()}")
    print("Original raw dataset unchanged.")


if __name__ == "__main__":
    main()