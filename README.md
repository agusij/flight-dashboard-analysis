# Flight Dashboard Analysis

A Streamlit portfolio project exploring how prices paid for nonstop, one-way U.S. tickets vary by route, airline and purchase window. The first analysis uses the August 2026 BTS DB1C release and starts with JFK → LAX.

## Start in VS Code

Open this project folder in VS Code and enable the Python and Jupyter extensions. In the integrated terminal, create an environment for the project:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install duckdb ipykernel
```

Open [the exploration notebook](notebooks/01_explore_db1c.ipynb), choose **Select Kernel**, and select the project's `.venv` Python environment. Run the cells from top to bottom. The first session covers the source schema, row count and a five-record preview.

The notebook reads `data/DB1C/DB1C.PUBLIC.202608.REL02.17NOV2026.parquet` directly. The original files stay local in `data/DB1C/`. [BTS downloads and documentation](https://www.bts.gov/topics/airlines-and-airports/origin-and-destination-survey-data-product)

## Build order

1. Profile the source and verify how it records itineraries, stops, airlines and fares.
2. Agree on the ticket filters and validate the first fare comparison in the notebook.
3. Build the preparation script to reproduce the compact dataset in `data/processed/`.
4. Build and verify the Streamlit dashboard locally, then deploy it on Community Cloud.

## Rebuild the dashboard dataset

After running the notebook, generate the compact JFK → LAX ticket sample from the same environment:

```bash
python scripts/prepare_data.py
```

The script writes `data/processed/jfk_lax_fares.csv` with the fare, operating airline and purchase window for each qualifying ticket. The August 2026 release should produce 16,841 rows.

To open the dashboard locally from the same environment:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```
