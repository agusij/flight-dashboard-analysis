"""Export route summaries and the reviewed JFK → LAX sample for the dashboard."""

import csv
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import duckdb

PROJECT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT / "data/DB1C/DB1C.PUBLIC.202608.REL02.17NOV2026.parquet"
OUTPUT = PROJECT / "data/processed/jfk_lax_fares.csv"

AIRPORT_REFERENCE = PROJECT / "data/reference/airports.csv"
AIRPORT_STATES_OUTPUT = PROJECT / "data/processed/airport_states.csv"

STATE_NAMES = dict(item.split(":", 1) for item in (
    "AK:Alaska|AL:Alabama|AR:Arkansas|AS:American Samoa|AZ:Arizona|CA:California|"
    "CO:Colorado|CT:Connecticut|DC:District of Columbia|DE:Delaware|FL:Florida|"
    "GA:Georgia|GU:Guam|HI:Hawaii|IA:Iowa|ID:Idaho|IL:Illinois|IN:Indiana|"
    "KS:Kansas|KY:Kentucky|LA:Louisiana|MA:Massachusetts|MD:Maryland|ME:Maine|"
    "MI:Michigan|MN:Minnesota|MO:Missouri|MP:Northern Mariana Islands|"
    "MS:Mississippi|MT:Montana|NC:North Carolina|ND:North Dakota|NE:Nebraska|"
    "NH:New Hampshire|NJ:New Jersey|NM:New Mexico|NV:Nevada|NY:New York|"
    "OH:Ohio|OK:Oklahoma|OR:Oregon|PA:Pennsylvania|PR:Puerto Rico|RI:Rhode Island|"
    "SC:South Carolina|SD:South Dakota|TN:Tennessee|TX:Texas|UT:Utah|"
    "VA:Virginia|VI:U.S. Virgin Islands|VT:Vermont|WA:Washington|WI:Wisconsin|"
    "WV:West Virginia|WY:Wyoming"
).split("|"))


QUERY = """
    SELECT
        CAST(TotalAmt AS DECIMAL(12, 2)) AS fare_usd,
        coalesce(nullif(trim(OpCarrier_1), ''), 'Unknown') AS operating_airline,
        CASE PurWinGrp
            WHEN '21AP' THEN '0–21 days'
            WHEN '2290' THEN '22–90 days'
            WHEN '91UP' THEN '91+ days'
            ELSE 'Unknown'
        END AS purchase_window,
        PurWinGrp AS purchase_window_code
    FROM read_parquet(?)
    WHERE Apt_1 = 'JFK' AND Apt_2 = 'LAX'
        AND CouponSeg = 1
        AND nullif(trim(ViaApt_1), '') IS NULL
        AND TotalAmt >= 0
    ORDER BY operating_airline, purchase_window, fare_usd, purchase_window_code
"""


MARKETS_OUTPUT = PROJECT / "data/processed/market_summary.csv"
MARKET_FILTERS = """
    WHERE CouponSeg = 1
        AND nullif(trim(ViaApt_1), '') IS NULL
        AND nullif(trim(Apt_1), '') IS NOT NULL
        AND nullif(trim(Apt_2), '') IS NOT NULL
        AND trim(Apt_1) <> trim(Apt_2)
        AND coalesce(trim(OpCarrier_1), '') NOT IN ('--', 'BUS', 'TRN')
        AND TotalAmt >= 0
"""

MARKETS_QUERY = f"""
    SELECT
        trim(Apt_1) AS origin,
        trim(Apt_2) AS destination,
        count(*) AS sampled_tickets,
        count(*) FILTER (WHERE TotalAmt > 0) AS paid_tickets,
        count(*) FILTER (WHERE TotalAmt = 0) AS zero_fare_tickets,
        round(median(TotalAmt) FILTER (WHERE TotalAmt > 0), 2) AS median_paid_usd
    FROM read_parquet(?)
    {MARKET_FILTERS}
    GROUP BY origin, destination
    ORDER BY origin, destination
"""


DETAILS_OUTPUT = PROJECT / "data/processed/route_details.csv"
DETAILS_QUERY = f"""
    WITH tickets AS (
        SELECT trim(Apt_1) AS origin, trim(Apt_2) AS destination,
            coalesce(nullif(trim(OpCarrier_1), ''), 'Unknown') AS airline,
            CASE PurWinGrp
                WHEN '21AP' THEN '0–21 days'
                WHEN '2290' THEN '22–90 days'
                WHEN '91UP' THEN '91+ days'
                ELSE 'Unknown'
            END AS purchase_window,
            TotalAmt AS fare,
            CASE WHEN TotalAmt > 0 AND TaxAmt BETWEEN 0 AND TotalAmt THEN TaxAmt END AS valid_tax
        FROM read_parquet(?)
        {MARKET_FILTERS}
    )
    SELECT origin, destination, airline, purchase_window,
        count(*) AS sampled_tickets,
        count(*) FILTER (WHERE fare > 0) AS paid_tickets,
        count(*) FILTER (WHERE fare = 0) AS zero_fare_tickets,
        round(median(fare) FILTER (WHERE fare > 0), 2) AS median_paid_usd,
        round(quantile_cont(fare, 0.25) FILTER (WHERE fare > 0), 2) AS p25_usd,
        round(quantile_cont(fare, 0.75) FILTER (WHERE fare > 0), 2) AS p75_usd,
        avg(fare) FILTER (WHERE fare > 0) AS mean_paid_usd,
        coalesce(sum(CAST(fare AS DECIMAL(12, 2))) FILTER (WHERE fare > 0), 0) AS ticket_value_usd,
        count(valid_tax) AS tax_ticket_count,
        sum(CAST(valid_tax AS DECIMAL(12, 2))) AS reported_tax_usd,
        sum(CAST(fare AS DECIMAL(12, 2))) FILTER (WHERE valid_tax IS NOT NULL)
            AS tax_eligible_fare_usd
    FROM tickets
    GROUP BY GROUPING SETS (
        (origin, destination),
        (origin, destination, airline),
        (origin, destination, purchase_window),
        (origin, destination, airline, purchase_window)
    )
    ORDER BY origin, destination, airline NULLS FIRST, purchase_window NULLS FIRST
"""


MONTHLY_METRICS_OUTPUT = PROJECT / "data/processed/monthly_route_metrics.csv"
MONTHLY_METRICS_QUERY = f"""
    WITH tickets AS (
        SELECT
            make_date(RpYear, RpMonth, 1) AS report_month,
            trim(Apt_1) AS origin, trim(Apt_2) AS destination,
            coalesce(nullif(trim(OpCarrier_1), ''), 'Unknown') AS airline,
            CAST(TotalAmt AS DECIMAL(12, 2)) AS fare,
            CASE WHEN TaxAmt BETWEEN 0 AND TotalAmt
                THEN CAST(TaxAmt AS DECIMAL(12, 2))
            END AS tax
        FROM read_parquet(?, union_by_name = true)
        {MARKET_FILTERS}
        AND TotalAmt > 0
        AND RpYear IS NOT NULL AND RpMonth BETWEEN 1 AND 12
    )
    SELECT report_month, origin, destination, airline,
        count(*) AS paid_tickets, round(median(fare), 2) AS median_paid_usd,
        count(tax) AS tax_ticket_count,
        sum(tax) AS reported_tax_usd,
        sum(fare) FILTER (WHERE tax IS NOT NULL) AS tax_eligible_fare_usd
    FROM tickets
    GROUP BY GROUPING SETS (
        (report_month, origin, destination),
        (report_month, origin, destination, airline)
    )
    ORDER BY report_month, origin, destination, airline NULLS FIRST
"""


def monthly_parquet_files():
    releases = {}
    pattern = re.compile(r"DB1C\.PUBLIC\.(\d{6})\.REL(\d+)\.[^.]+\.parquet")
    for path in sorted(SOURCE.parent.glob("DB1C.PUBLIC.*.parquet")):
        match = pattern.fullmatch(path.name)
        if match:
            month, release = match.groups()
            previous = releases.get(month)
            if previous is None or int(release) > previous[0]:
                releases[month] = (int(release), str(path))
    return [release[1] for _, release in sorted(releases.items())]



def write_export(db, query, output, source=None):
    result = db.execute(query, [str(SOURCE) if source is None else source])
    columns = [column[0] for column in result.description]
    rows = result.fetchall()
    if not rows:
        raise ValueError(f"No records to export to {output.name}")

    write_csv(output, columns, rows)


def write_csv(output, columns, rows):
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=output.parent, delete=False
    ) as file:
        temporary = Path(file.name)
        try:
            writer = csv.writer(file, lineterminator="\n")
            writer.writerow(columns)
            writer.writerows(rows)
            file.close()
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)

    print(f"Wrote {len(rows):,} rows to {output.relative_to(PROJECT)}")


def write_airport_states():
    with AIRPORT_REFERENCE.open(encoding="utf-8", newline="") as file:
        rows = []
        for airport in csv.DictReader(file):
            country, _, subdivision = airport["region"].partition("-")
            state_code = subdivision if country == "US" else country
            if state_code in STATE_NAMES:
                rows.append((airport["code"], state_code, STATE_NAMES[state_code], airport["region"]))
    write_csv(AIRPORT_STATES_OUTPUT, ("airport", "state_code", "state_name", "source_region"), rows)



def main():
    if not SOURCE.is_file():
        raise FileNotFoundError(f"Expected the BTS Parquet file at {SOURCE}")

    with duckdb.connect() as db:
        write_export(db, QUERY, OUTPUT)
        write_export(db, MARKETS_QUERY, MARKETS_OUTPUT)
        write_export(db, DETAILS_QUERY, DETAILS_OUTPUT)
        write_export(db, MONTHLY_METRICS_QUERY, MONTHLY_METRICS_OUTPUT, monthly_parquet_files())
    write_airport_states()


if __name__ == "__main__":
    main()
