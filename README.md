# Flight Fare Explorer

An interactive Streamlit dashboard for U.S. nonstop, one-way fares. It uses public Bureau of Transportation Statistics (BTS) DB1C ticket samples. The market snapshot is August 2026. Monthly comparisons cover June through August 2026.

## Explore the dashboard

[Open the live Flight Fare Explorer](https://agusij-flight-fare-explorer.streamlit.app/) and click **Try JFK → LAX** to load the route across all three tabs.

![Market Explorer map of routes from JFK alongside the JFK to LAX fare summary, showing a $361.40 median paid fare](docs/images/market-explorer-jfk-lax.jpg)

In the August 2026 BTS sample, Delta's mean paid fare on JFK → LAX was $224.79 above JetBlue's across the three documented booking windows. Applying the same booking-window mix to both airlines narrowed the gap to $190.09. See **Airline Benchmark** for the comparison.

Use the top navigation to switch between **Flight Fare Explorer** and **Documentation**. The in-app guide explains route selection, metric definitions, and the data coverage.

- **Market Explorer** filters origins by state or territory. Switch the map between median fare and ticket volume, then select a destination to update the linked analysis views. Its summary shows the fare rank among visible destinations. Expand **Route data** to see the scatterplot and full table. The default route cutoff is 500 positive fares. **See all routes** removes that cutoff.
- **Route Deep Dive** shows median paid fare, sample ticket value, airline shares, booking-window fare ranges, and taxes. Turn off **Follow Market Explorer** to choose a route here.
- **Airline Benchmark** opens with a route takeaway based on standardized fares or the available carrier sample. It compares monthly median fares and positive ticket counts for selected operating airlines. Turn off **Follow Route Deep Dive** to choose an independent route in this tab. A monthly median needs at least 50 positive fares. The sample-size chart keeps smaller groups, and gaps mark months without eligible observations. The August comparison shows booking-window coverage and, where supported, observed and standardized carrier means.

## Run locally

The repository includes the compact data exports used by Streamlit.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Reproduce the analysis in VS Code

Install the Python and Jupyter extensions, then install the analysis dependencies in the same environment:

```bash
python -m pip install duckdb ipykernel
```

Download the **June, July, and August 2026** public DB1C archives, extract their Parquet members into `data/DB1C/`, and select `.venv` as the notebook kernel. The August notebook expects `DB1C.PUBLIC.202608.REL02.17NOV2026.parquet`. [BTS downloads and documentation](https://www.bts.gov/topics/airlines-and-airports/origin-and-destination-survey-data-product)

1. [Explore DB1C](notebooks/01_explore_db1c.ipynb) establishes the source schema, route filters, and a JFK → LAX fare baseline.
2. [Market Coverage](notebooks/02_market_coverage.ipynb) measures filter attrition and sample coverage, then audits fare and tax quality, zero fares, and repeated ticket profiles.
3. [Airline Benchmark](notebooks/03_airline_benchmark.ipynb) compares booking windows, tests eligibility thresholds, and estimates uncertainty for the JFK → LAX benchmark.

Rebuild the exports from the project root:

```bash
python scripts/prepare_data.py
```

| Export in `data/processed/` | Contents |
| --- | --- |
| `market_summary.csv` | August route totals and median paid fares |
| `route_details.csv` | August route, airline, and purchase-window metrics |
| `monthly_route_metrics.csv` | Reporting month, route, airline, paid ticket counts, median fares, and tax totals |
| `airport_states.csv` | Full state and territory labels alongside source region codes |
| `jfk_lax_fares.csv` | Reference ticket sample for the first notebook, including the original window code |

The pipeline selects the highest release number available for each monthly period. Raw BTS files and virtual environments stay outside Git via `.gitignore`. Commit the compact CSVs and map reference files with the app so a fresh clone can run.

## Metric definitions

- A route is a directional airport pair. The analysis keeps one-segment tickets with an empty intermediate-stop field. Paid-fare statistics use positive ticket amounts, including reported taxes and fees. Reported $0 fares are counted separately.
- Sample ticket value is the sum of positive ticket amounts in the BTS sample. It is an observed sample total.
- The purchase-window label **Unknown** includes the original code `21UP`. Overall positive-fare metrics include those tickets, while booking-window charts use documented groups.
- Average tax and tax share use the same positive-fare tickets with reported taxes between zero and the total fare. Tax share is the sum of taxes divided by the sum of those ticket amounts.
- Standardized mean fares apply the same route-level purchase-window weights to every eligible airline. The comparison needs at least two carriers with 50 positive fares in each documented window. Cabin mix, fare rules, and travel dates can still affect observed prices.

## Map and deployment

Airport coordinates come from [OurAirports](https://ourairports.com/data/). U.S. state outlines come from [US Atlas 3.0.1](https://github.com/topojson/us-atlas).

For Streamlit Community Cloud, select `main` and `app.py` from the GitHub repository. The app installs dependencies from `requirements.txt` and reads the committed processed data and map references. [Streamlit deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
