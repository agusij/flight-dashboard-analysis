"""In-app documentation for Flight Fare Explorer."""

import streamlit as st

st.markdown(
    """
    Use Flight Fare Explorer to compare prices paid for nonstop, one-way U.S.
    tickets in the BTS DB1C sample.

    ## Try JFK → LAX

    Open **Flight Fare Explorer** and click **Try JFK → LAX** to load the
    route across all three tabs. Open **Airline Benchmark** to compare the
    observed and standardized mean fares.

    In the August 2026 BTS sample, Delta's mean paid fare on JFK → LAX was
    $224.79 above JetBlue's across the three documented booking windows.
    Applying the same booking-window mix to both airlines narrowed the
    gap to $190.09.

    ## Choose a route

    1. In **Market Explorer**, choose an origin state or territory, then an
       origin airport. The airport list follows the state filter.
    2. Choose a destination on the map or from the dropdown. The map fits the
       visible airports when the filters change. Switch between **Median fare**
       and **Ticket volume** to compare destinations. The selected route summary
       shows its median fare rank. Open **Route data** to see the full table.
    3. If the route list is empty, choose **See all routes** to include smaller
       samples. The default cutoff is 500 positive fares per route.

    ## Explore fares and taxes

    Open **Route Deep Dive** to see the selected route. Turn off **Follow
    Market Explorer** to choose a different route here. The operating airline
    filter updates the fare and tax views. The airline-share chart shows how
    all airlines on the route contribute to ticket count and ticket value.

    The booking-window fare chart shows the median and the middle half of
    paid fares. The tax charts compare booking windows and reporting months.

    ## Compare airlines

    **Airline Benchmark** follows Route Deep Dive by default. Turn off **Follow
    Route Deep Dive** to choose a route in this tab.

    - **Monthly carrier fares** displays median paid fares and sample sizes
      from June through August 2026. A median needs 50 positive fares for that
      airline and month. Smaller samples still appear in the volume chart.
    - **August carrier comparisons** show each eligible carrier's median
      relative to the route median for the same booking window. A window
      needs two carriers with at least 50 positive fares each.
    - **Standardized mean fare** applies the route's booking-window mix to
      every eligible carrier. Each carrier needs 50 positive fares in each
      of the three documented windows. Travel dates, cabins, and fare rules
      can still affect the comparison.

    ## Read the metrics

    | Metric | Definition |
    |---|---|
    | Positive fares | Tickets with a reported amount above $0. Price statistics use these tickets. |
    | Reported $0 fares | Tickets with a recorded zero amount. They appear in sample counts and are tracked separately. |
    | Sample ticket value | Sum of positive amounts in the sample, including reported taxes and fees. |
    | Average tax per ticket | Total reported tax divided by the number of positive-fare tickets with usable tax data. |
    | Tax share | Reported taxes divided by the total amounts paid for those same tickets. |
    | Unknown purchase window | Unmapped or missing codes, including `21UP`. Positive fares with an unknown window contribute to overall fare statistics. |

    ## Data coverage

    The market snapshot and booking-window benchmarks use **August 2026**.
    The monthly fare and tax views use **June–August 2026 BTS reporting months**.
    Figures describe sampled ticket amounts in USD. The dollar totals describe
    what those sampled passengers paid, including reported taxes and fees.

    [BTS DB1C data and field guide](https://www.bts.gov/topics/airlines-and-airports/origin-and-destination-survey-data-product)
    """
)
