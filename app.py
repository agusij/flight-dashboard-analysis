import csv
from collections import defaultdict
from pathlib import Path
from statistics import median

import streamlit as st

DATA_FILE = Path(__file__).resolve().parent / "data/processed/jfk_lax_fares.csv"


def load_tickets():
    with DATA_FILE.open(encoding="utf-8", newline="") as file:
        return [
            (row["operating_airline"], row["purchase_window"], float(row["fare_usd"]))
            for row in csv.DictReader(file)
        ]


st.set_page_config(page_title="Flight Fare Explorer")
st.title("Flight Fare Explorer")
st.subheader("JFK → LAX")
st.caption("August 2026 · Nonstop, one-way tickets · Prices in USD, including taxes and fees")

if not DATA_FILE.is_file():
    st.error("The fare dataset is missing. Run python scripts/prepare_data.py to generate it.")
    st.stop()

tickets = load_tickets()
if not tickets:
    st.info("The fare dataset contains no tickets.")
    st.stop()

airlines = sorted({airline for airline, _, _ in tickets})
selected_airline = st.selectbox("Operating airline", ["All airlines", *airlines])
fares_by_window = defaultdict(list)

for airline, window, fare in tickets:
    if selected_airline == "All airlines" or airline == selected_airline:
        fares_by_window[window].append(fare)

fares = [fare for group in fares_by_window.values() for fare in group]
count_column, median_column = st.columns(2)
count_column.metric("Tickets in sample", f"{len(fares):,}")
median_column.metric("Median ticket price", f"${median(fares):,.2f}")

summary = [
    {
        "Purchase window": window,
        "Median fare (USD)": round(median(group), 2),
        "Tickets": len(group),
    }
    for window, group in sorted(fares_by_window.items())
]

st.subheader("Median fare by purchase window")
st.bar_chart(summary, x="Purchase window", y="Median fare (USD)")
st.dataframe(
    summary,
    hide_index=True,
    column_config={"Median fare (USD)": st.column_config.NumberColumn(format="dollar")},
)
st.caption("Source [BTS DB1C Origin and Destination Survey](https://www.bts.gov/topics/airlines-and-airports/origin-and-destination-survey-data-product).")
