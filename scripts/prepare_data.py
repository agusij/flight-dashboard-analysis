"""Export the reviewed JFK → LAX ticket sample for the dashboard."""

import csv
from pathlib import Path
from tempfile import NamedTemporaryFile

import duckdb

PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT / "data/DB1C/DB1C.PUBLIC.202608.REL02.17NOV2026.parquet"
OUTPUT = PROJECT / "data/processed/jfk_lax_fares.csv"

QUERY = """
    SELECT
        CAST(TotalAmt AS DECIMAL(12, 2)) AS fare_usd,
        coalesce(nullif(trim(OpCarrier_1), ''), 'Unknown') AS operating_airline,
        CASE PurWinGrp
            WHEN '21AP' THEN '0–21 days'
            WHEN '2290' THEN '22–90 days'
            WHEN '91UP' THEN '91+ days'
            ELSE 'Unknown'
        END AS purchase_window
    FROM read_parquet(?)
    WHERE Apt_1 = 'JFK' AND Apt_2 = 'LAX'
        AND CouponSeg = 1
        AND nullif(trim(ViaApt_1), '') IS NULL
        AND TotalAmt > 0
    ORDER BY operating_airline, purchase_window, fare_usd
"""


def main():
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Expected the BTS Parquet file at {SOURCE}")

    with duckdb.connect() as db:
        rows = db.execute(QUERY, [str(SOURCE)]).fetchall()
    if not rows:
        raise ValueError("The route filter returned no tickets.")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=OUTPUT.parent, delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(("fare_usd", "operating_airline", "purchase_window"))
            writer.writerows(rows)
            file.close()
            temporary.replace(OUTPUT)
        finally:
            temporary.unlink(missing_ok=True)

    print(f"Wrote {len(rows):,} tickets to {OUTPUT.relative_to(PROJECT)}")


if __name__ == "__main__":
    main()
