import csv
import json
from datetime import date
from math import asinh, atan, degrees, log2, pi, radians, sinh, sqrt, tan
from pathlib import Path

import pydeck as pdk
import streamlit as st

DATA_DIR = Path(__file__).resolve().parent / "data/processed"
DETAILS_FILE = DATA_DIR / "route_details.csv"
MARKETS_FILE = DATA_DIR / "market_summary.csv"
MONTHLY_METRICS_FILE = DATA_DIR / "monthly_route_metrics.csv"
REFERENCE_DIR = DATA_DIR.parent / "reference"
WINDOWS = ["0–21 days", "22–90 days", "91+ days"]
MAP_HEIGHT = 430



def apply_dashboard_theme(dark):
    background, foreground, surface, border = (
        ("#111827", "#e7eef8", "#202d40", "#45556a")
        if dark else ("#f8fafc", "#172638", "#edf2f7", "#cbd5e1")
    )
    # Streamlit's grids paint their cells on canvas using the browser's native app theme.
    # Convert the grid palette only when our toggle differs from that native theme.
    native_dark = st.context.theme.type == "dark"
    grid_filter = "invert(1) hue-rotate(180deg)" if native_dark != dark else "none"
    st.html(f"""
        <style>
        .stApp, [data-testid="stHeader"] {{
            color-scheme: {"dark" if dark else "light"};
            background: {background};
            color: {foreground};
        }}
        .stApp :is([data-testid="stTopNavLink"], [data-testid="stTopNavDropdownLink"]) {{
            color: {foreground};
        }}
        .stApp :is([data-testid="stTopNavLink"], [data-testid="stTopNavDropdownLink"]) span {{
            color: inherit;
        }}
        .stApp :is([data-testid="stTopNavLink"], [data-testid="stTopNavDropdownLink"]):is(
            [aria-current="page"], :hover, :focus-visible
        ) {{
            background-color: {surface};
            color: {foreground};
        }}
        .stApp :is(h1, h2, h3, p, label, [role="tab"], [data-testid="stMetricValue"],
          [data-testid="stWidgetLabel"], [data-testid="stExpander"] summary) {{
            color: {foreground};
        }}
        .stApp [data-baseweb="select"] > div, .stApp [data-testid="stBaseButton-secondary"],
        .stApp [data-testid="stExpander"] details {{
            background: {surface};
            color: {foreground};
            border-color: {border};
        }}
        .stApp [data-testid="stExpander"] summary {{
            background-color: {surface};
            color: {foreground};
        }}
        .stApp [data-testid="stExpander"] summary:is(:hover, :focus-visible) {{
            background-color: {border};
        }}
        .stApp [data-testid="stDataFrame"] canvas {{
            filter: {grid_filter};
        }}
        .stApp [data-baseweb="select"] :is(input, svg) {{
            color: {foreground};
        }}
        [data-baseweb="popover"]:has([role="option"]),
        [data-baseweb="popover"]:has([role="option"]) > div,
        [data-baseweb="popover"] :is([role="listbox"], [data-baseweb="menu"], [data-testid="stSelectboxVirtualDropdown"]) {{
            color-scheme: {"dark" if dark else "light"};
            background-color: {surface};
            color: {foreground};
        }}
        [data-baseweb="popover"] [role="option"] {{
            background-color: {surface};
            color: {foreground};
        }}
        [data-baseweb="popover"] [role="option"]:is(:hover, :focus-visible, [aria-selected="true"]) {{
            background-color: {border};
        }}
        </style>
    """)


def show_chart(data, spec):
    dark = st.session_state["dark_mode"]
    foreground = "#e7eef8" if dark else "#172638"
    grid = "#45556a" if dark else "#d7e0eb"
    spec["config"] = {
        "background": "transparent",
        "view": {"stroke": None},
        "axis": {"labelColor": foreground, "titleColor": foreground,
                 "gridColor": grid, "domainColor": grid, "tickColor": grid},
        "legend": {"labelColor": foreground, "titleColor": foreground},
    }
    st.vega_lite_chart(data, spec, theme=None)


def clear_sample_minimum():
    st.session_state["minimum_paid_tickets"] = 0


def select_demo_route(minimum):
    st.session_state.update({
        "explorer_state": "All states and territories",
        "explorer_origin": "JFK",
        "minimum_paid_tickets": minimum,
        "route_origin": "JFK",
        "route_destination": "LAX",
        "follow_market_explorer": True,
        "follow_route_deep_dive": True,
    })


@st.cache_data
def load_map_reference():
    with (REFERENCE_DIR / "airports.csv").open(encoding="utf-8", newline="") as file:
        airports = {
            row["code"]: {
                "Airport": row["name"], "Latitude": float(row["latitude"]),
                "Longitude": float(row["longitude"]), "Region": row["region"],
            }
            for row in csv.DictReader(file)
        }
    boundaries = json.loads((REFERENCE_DIR / "us-states.geojson").read_text(encoding="utf-8"))
    return airports, boundaries


def select_map_destination(chart_key, destinations):
    points = st.session_state[chart_key]["selection"]["objects"].get("destinations", [])
    if points and points[-1]["Destination"] in destinations:
        st.session_state["route_destination"] = points[-1]["Destination"]


def destination_map_view(coordinates):
    # Fit the markers in Web Mercator with padding for a narrow map column.
    # Excluding the largest longitude gap also keeps dateline routes in view.
    longitudes = sorted(longitude % 360 for longitude, _ in coordinates)
    following = longitudes[1:] + [longitudes[0] + 360]
    gap, west, east = max(
        (right - left, right, left + 360) for left, right in zip(longitudes, following)
    )
    x_span = (360 - gap) / 360
    mercator_y = [
        asinh(tan(radians(max(-85.05113, min(85.05113, latitude)))))
        for _, latitude in coordinates
    ]
    south, north = min(mercator_y), max(mercator_y)
    y_span = (north - south) / (2 * pi)

    padding = 44
    inner_width = 300 - 2 * padding
    inner_height = MAP_HEIGHT - 2 * padding
    scale = max(x_span / inner_width, y_span / inner_height, 1 / (512 * 2**6))
    return pdk.ViewState(
        longitude=((west + east) / 2 + 180) % 360 - 180,
        latitude=degrees(atan(sinh((south + north) / 2))),
        zoom=log2(1 / (512 * scale)),
    )


FARE_COLORS = ([33, 115, 175], [106, 36, 143])


def volume_radius(count, maximum):
    return sqrt(25 + 375 * count / maximum) if maximum else 5


def show_map_legend(mode, fares, counts):
    if not fares:
        st.caption("Gray markers indicate routes with reported $0 fares only.")
        return
    if mode == "Median fare":
        low, high = min(fares), max(fares)
        if low == high:
            st.caption(f"Median paid fare: ${low:,.2f} · Gray markers indicate no positive fares.")
            return
        colors = ", ".join(f"rgb({', '.join(map(str, color))})" for color in FARE_COLORS)
        st.html(f"""
            <div style="display:flex;align-items:center;flex-wrap:wrap;gap:8px;font-size:.85rem">
                <strong>Median paid fare</strong><span>${low:,.0f}</span>
                <span aria-hidden="true" style="width:82px;height:7px;border-radius:4px;
                    background:linear-gradient(90deg, {colors})"></span>
                <span>${high:,.0f}</span><span>· Gray: no positive fares</span>
            </div>
        """)
        return

    low_count, high_count = min(counts), max(counts)
    samples = sorted({low_count, high_count})
    circles = " ".join(
        f'<span style="display:inline-flex;align-items:center;gap:6px">'
        f'<span aria-hidden="true" style="width:{2 * volume_radius(count, high_count):.0f}px;'
        f'height:{2 * volume_radius(count, high_count):.0f}px;border-radius:50%;background:#167e75"></span>'
        f'<span>{count:,}</span></span>'
        for count in samples
    )
    st.html(f"""
        <div style="display:flex;align-items:center;flex-wrap:wrap;gap:12px;font-size:.85rem">
            <strong>Positive fare tickets</strong>{circles}<span>· Gray: no positive fares</span>
        </div>
    """)


def show_destination_map(origin, destination, routes, minimum, mode):
    airports, boundaries = load_map_reference()
    mapped_routes = [row for row in routes if row["Destination"] in airports]
    if not mapped_routes:
        st.info("Airport coordinates are unavailable for the current destinations.")
        return

    fares = [row["Median paid fare (USD)"] for row in mapped_routes if row["Median paid fare (USD)"] is not None]
    counts = [row["Positive fares"] for row in mapped_routes if row["Positive fares"] > 0]
    low, high = (min(fares), max(fares)) if fares else (0, 0)
    maximum = max(counts, default=0)
    points = []
    for row in mapped_routes:
        fare, count = row["Median paid fare (USD)"], row["Positive fares"]
        active = row["Destination"] == destination
        if fare is None:
            color = [112, 122, 135]
        elif mode == "Ticket volume":
            color = [22, 126, 117]
        else:
            fraction = (fare - low) / (high - low) if high > low else 0
            color = [round(start + fraction * (end - start))
                     for start, end in zip(*FARE_COLORS)]
        points.append({
            **row, **airports[row["Destination"]],
            "Radius": volume_radius(count, maximum) if mode == "Ticket volume" else 8,
            "Color": color,
            "Outline": [17, 24, 39] if active else [255, 255, 255],
            "OutlineWidth": 3 if active else 1,
            "Fare": f"${fare:,.2f}" if fare is not None else "—",
            "Tickets": f"{count:,}",
        })

    origin_point = airports.get(origin)
    selected = next((point for point in points if point["Destination"] == destination), None)
    layers = [
        pdk.Layer("GeoJsonLayer", boundaries, id="states", get_fill_color=[216, 228, 238],
                  get_line_color=[248, 250, 252], line_width_min_pixels=1),
    ]
    if origin_point and selected:
        layers.append(pdk.Layer(
            "GreatCircleLayer", [{"start": [origin_point["Longitude"], origin_point["Latitude"]],
                                 "end": [selected["Longitude"], selected["Latitude"]]}],
            id="route", great_circle=True, get_source_position="start", get_target_position="end",
            get_source_color=[15, 118, 110], get_target_color=[15, 118, 110], width_min_pixels=2,
        ))
    if origin_point:
        layers.append(pdk.Layer(
            "ScatterplotLayer", [origin_point], id="origin", get_position="[Longitude, Latitude]",
            get_fill_color=[30, 41, 59], get_radius=10, radius_units="pixels",
            stroked=True, get_line_color=[255, 255, 255], line_width_min_pixels=2,
        ))
    layers.append(pdk.Layer(
        "ScatterplotLayer", points, id="destinations", pickable=True, auto_highlight=True,
        get_position="[Longitude, Latitude]", get_fill_color="Color", get_radius="Radius",
        radius_units="pixels", stroked=True, get_line_color="Outline",
        get_line_width="OutlineWidth", line_width_units="pixels", line_width_min_pixels=1,
    ))
    coordinates = [
        [point["Longitude"], point["Latitude"]] for point in points + ([origin_point] if origin_point else [])
    ]
    view = destination_map_view(coordinates)
    state = st.session_state["explorer_state"]
    key = f"destination_map_{state}_{origin}_{minimum}"
    st.pydeck_chart(
        pdk.Deck(layers, initial_view_state=view, map_provider="carto",
                 map_style="dark" if st.session_state["dark_mode"] else "light",
                 tooltip={"text": "{Destination} · {Airport}\nMedian paid fare: {Fare}\nPositive fares: {Tickets}"}),
        key=key, height=MAP_HEIGHT,
        on_select=lambda: select_map_destination(key, {point["Destination"] for point in points}),
    )
    show_map_legend(mode, fares, counts)
    if len(points) < len(routes):
        st.caption("Use the destination selector for routes without a map marker.")


def load_markets():
    if not MARKETS_FILE.is_file():
        return []
    with MARKETS_FILE.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


@st.cache_data
def load_airport_states():
    path = DATA_DIR / "airport_states.csv"
    with path.open(encoding="utf-8", newline="") as file:
        return {row["airport"]: row["state_name"] for row in csv.DictReader(file)}


def origin_picker(markets, state_column, origin_column, prefix, preferred, minimum=0):
    state_by_airport = load_airport_states()
    origins = sorted({row["origin"] for row in markets})
    states = sorted({state_by_airport[origin] for origin in origins if origin in state_by_airport})
    state = state_column.selectbox(
        "Origin state or territory", ["All states and territories", *states], key=f"{prefix}_state",
    )
    eligible = [
        origin for origin in origins
        if state == "All states and territories" or state_by_airport.get(origin) == state
    ]
    key = f"{prefix}_origin"
    if st.session_state.get(key) not in eligible:
        if preferred in eligible:
            default = preferred
        else:
            samples = {origin: [] for origin in eligible}
            for row in markets:
                if row["origin"] in samples:
                    samples[row["origin"]].append(int(row["paid_tickets"]))
            default = max(
                eligible,
                key=lambda origin: (
                    sum(count >= minimum for count in samples[origin]),
                    max(samples[origin]),
                ),
            )
        st.session_state[key] = default

    airports, _ = load_map_reference()
    return origin_column.selectbox(
        "Origin airport", eligible, key=key,
        format_func=lambda code: f"{code} · {airports[code]['Airport']}" if code in airports else code,
    )



def show_market_explorer(markets):
    origins = sorted({row["origin"] for row in markets})
    if not origins:
        st.info("Market data is unavailable. Run python scripts/prepare_data.py to generate it.")
        return

    state_column, origin_column, minimum_column = st.columns(3)
    minimum = minimum_column.selectbox(
        "Minimum paid tickets per route", [0, 100, 500, 1000], index=2,
        format_func=lambda value: f"{value:,}" if value else "See all routes",
        key="minimum_paid_tickets",
    )
    origin = origin_picker(markets, state_column, origin_column, "explorer", "JFK", minimum)
    routes = [
        {
            "Destination": row["destination"],
            "Median paid fare (USD)": float(row["median_paid_usd"]) if row["median_paid_usd"] else None,
            "Sampled tickets": int(row["sampled_tickets"]),
            "Positive fares": int(row["paid_tickets"]),
            "Reported $0 fares": int(row["zero_fare_tickets"]),
        }
        for row in markets
        if row["origin"] == origin and int(row["paid_tickets"]) >= minimum
    ]
    routes.sort(key=lambda row: (-(row["Median paid fare (USD)"] or 0), row["Destination"]))

    st.subheader(f"Departures from {origin}")
    if not routes:
        highest_sample = max(int(row["paid_tickets"]) for row in markets if row["origin"] == origin)
        st.info(f"No destinations from {origin} have {minimum:,} positive fares. "
                f"The largest sample has {highest_sample:,}.")
        st.button(f"See all routes from {origin}", on_click=clear_sample_minimum)
        return
    if minimum:
        st.caption(f"{len(routes):,} destinations have at least {minimum:,} positive fares.")
    else:
        st.caption(f"Showing all {len(routes):,} destinations in the sample.")

    destinations = sorted(row["Destination"] for row in routes)
    if st.session_state.get("route_origin") != origin or st.session_state.get("route_destination") not in destinations:
        st.session_state["route_origin"] = origin
        st.session_state["route_destination"] = "LAX" if origin == "JFK" and "LAX" in destinations else destinations[0]
    paid_routes = [row for row in routes if row["Positive fares"]]
    map_column, summary_column = st.columns([3, 1], gap="large")
    with summary_column:
        destination = st.selectbox("Destination", destinations, key="route_destination")
        selected = next(row for row in routes if row["Destination"] == destination)
        st.subheader(f"{origin} → {destination}")
        fare = selected["Median paid fare (USD)"]
        st.metric("Median paid fare", f"${fare:,.2f}" if fare is not None else "—")
        st.caption(
            f"{selected['Positive fares']:,} positive fares · "
            f"{selected['Reported $0 fares']:,} reported $0 fares"
        )
        if fare is not None:
            rank = 1 + sum(row["Median paid fare (USD)"] > fare for row in paid_routes)
            tied = sum(row["Median paid fare (USD)"] == fare for row in paid_routes) > 1
            label = f"Tied for #{rank}" if tied else f"#{rank}"
            st.markdown(f"**{label} of {len(paid_routes):,} destinations by median paid fare**")
            st.caption("Ranked highest fare first among destinations that meet the current filters.")
    with map_column:
        mode = st.radio("Map measure", ["Median fare", "Ticket volume"], horizontal=True)
        st.caption("Click a destination to update the linked analysis views.")
        show_destination_map(origin, destination, routes, minimum, mode)

    with st.expander("Route data"):
        if paid_routes:
            st.markdown("**Fare and sample size by destination**")
            show_chart(paid_routes, {
                "mark": {"type": "circle", "size": 95},
                "height": 320,
                "encoding": {
                    "x": {"field": "Positive fares", "type": "quantitative",
                          "title": "Positive fare records (log scale)", "scale": {"type": "log"}},
                    "y": {"field": "Median paid fare (USD)", "type": "quantitative",
                          "scale": {"zero": False}, "axis": {"format": "$,.0f"}},
                    "color": {"condition": {"test": f"datum.Destination === '{destination}'", "value": "#0f766e"},
                              "value": "#93a9bf"},
                    "tooltip": [{"field": field, "type": "nominal" if field == "Destination" else "quantitative"}
                                for field in routes[0]],
                },
            })
        st.dataframe(
            routes, hide_index=True,
            column_config={"Median paid fare (USD)": st.column_config.NumberColumn(format="dollar")},
        )
        st.caption("Sampled tickets shown here have a reported positive or $0 fare. Medians use positive fares only.")

    return origin, destination


def select_analysis_route(markets, linked_route, *, prefix, linked_view):
    if not markets:
        return None

    follow = st.toggle(
        f"Follow {linked_view}", value=True, key=f"follow_{linked_view.lower().replace(' ', '_')}",
        help="Turn this off to choose an origin and destination here.",
    )
    if follow and linked_route:
        return linked_route
    if follow:
        st.caption(f"{linked_view} has no selected route. Choose one below to continue.")

    preferred_origin, preferred_destination = linked_route or ("JFK", "LAX")
    state_column, origin_column, destination_column = st.columns(3)
    origin = origin_picker(markets, state_column, origin_column, prefix, preferred_origin)
    destinations = sorted(row["destination"] for row in markets if row["origin"] == origin)
    destination = destination_column.selectbox(
        "Destination airport", destinations,
        index=destinations.index(preferred_destination) if preferred_destination in destinations else 0,
        key=f"{prefix}_destination_{origin}",
    )
    return origin, destination


def route_rows(route):
    if route is None or not DETAILS_FILE.is_file():
        return []
    with DETAILS_FILE.open(encoding="utf-8", newline="") as file:
        return [
            row for row in csv.DictReader(file)
            if (row["origin"], row["destination"]) == route
        ]


def show_airline_shares(overall):
    route = overall[""]
    ticket_total = int(route["sampled_tickets"])
    value_total = float(route["ticket_value_usd"])
    carriers = sorted(
        (row for airline, row in overall.items() if airline),
        key=lambda row: (-int(row["sampled_tickets"]), row["airline"]),
    )
    shares = []
    for row in carriers:
        airline = row["airline"]
        tickets = int(row["sampled_tickets"])
        value = float(row["ticket_value_usd"])
        shares.append({
            "Airline": airline, "Measure": "Ticket share", "Share": tickets / ticket_total,
            "Sampled tickets": tickets, "Sample ticket value (USD)": value,
        })
        if value_total:
            shares.append({
                "Airline": airline, "Measure": "Ticket value share", "Share": value / value_total,
                "Sampled tickets": tickets, "Sample ticket value (USD)": value,
            })

    st.markdown("**Airline share of tickets and ticket value**")
    st.caption("Shares compare all operating airlines on this route. Ticket counts include reported $0 fares. Ticket value uses positive fares.")
    measures = ["Ticket share", "Ticket value share"]
    show_chart(shares, {
        "height": max(180, 90 + 43 * len(carriers)),
        "mark": {"type": "bar", "cornerRadiusEnd": 3},
        "encoding": {
            "y": {"field": "Airline", "type": "nominal", "sort": [row["airline"] for row in carriers]},
            "yOffset": {"field": "Measure", "sort": measures},
            "x": {"field": "Share", "type": "quantitative", "axis": {"format": ".0%", "tickCount": 6}},
            "color": {"field": "Measure", "type": "nominal",
                      "scale": {"domain": measures, "range": ["#4678ae", "#0f8a78"]},
                      "legend": {"title": None, "orient": "top"}},
            "tooltip": [
                {"field": "Airline"}, {"field": "Measure"},
                {"field": "Share", "type": "quantitative", "format": ".1%"},
                {"field": "Sampled tickets", "type": "quantitative", "format": ","},
                {"field": "Sample ticket value (USD)", "type": "quantitative", "format": "$,.2f"},
            ],
        },
    })
    if not value_total:
        st.caption("Ticket value share is unavailable because all reported fares on this route are $0.")


def show_tax_comparison(rows, airline):
    st.markdown("**Ticket taxes by purchase window**")
    st.caption(
        "Both measures use positive-fare tickets with reported taxes. Tax share is total taxes "
        "divided by the total amount paid for those tickets, including tax."
    )
    windows = []
    for row in rows:
        count = int(row["tax_ticket_count"])
        if row["airline"] != airline or row["purchase_window"] not in WINDOWS or not count:
            continue
        tax = float(row["reported_tax_usd"])
        windows.append({
            "Purchase window": row["purchase_window"],
            "Average tax (USD)": tax / count,
            "Tax share": tax / float(row["tax_eligible_fare_usd"]),
            "Tickets with tax data": count,
            "Positive fares": int(row["paid_tickets"]),
        })
    if not windows:
        st.info("No positive fares with reported taxes and a documented booking window are available for this selection.")
        return

    left, right = st.columns(2)
    for column, field, display, color in (
        (left, "Average tax (USD)", "$,.2f", "#4678ae"),
        (right, "Tax share", ".1%", "#0f8a78"),
    ):
        with column:
            st.markdown("**Average tax per ticket**" if field != "Tax share" else "**Taxes as a share of the total fare**")
            show_chart(windows, {
                "height": 235,
                "mark": {"type": "bar", "cornerRadiusEnd": 3, "color": color},
                "encoding": {
                    "x": {"field": "Purchase window", "type": "nominal", "sort": WINDOWS,
                          "axis": {"labelAngle": 0}, "title": None},
                    "y": {"field": field, "type": "quantitative",
                          "axis": {"format": display, "tickCount": 5}},
                    "tooltip": [
                        {"field": "Purchase window"}, {"field": field, "type": "quantitative", "format": display},
                        {"field": "Tickets with tax data", "type": "quantitative", "format": ","},
                        {"field": "Positive fares", "type": "quantitative", "format": ","},
                    ],
                },
            })


def monthly_route_rows(route):
    if not route or not MONTHLY_METRICS_FILE.is_file():
        return [], []
    observed_months, rows = set(), []
    with MONTHLY_METRICS_FILE.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            observed_months.add(row["report_month"])
            if (row["origin"], row["destination"]) == route:
                rows.append(row)
    if not observed_months:
        return [], rows
    first, last = (date.fromisoformat(month) for month in (min(observed_months), max(observed_months)))
    periods = []
    for index in range(first.year * 12 + first.month - 1, last.year * 12 + last.month):
        year, month = divmod(index, 12)
        periods.append(date(year, month + 1, 1))
    return periods, rows


def show_monthly_tax_trend(periods, rows, airline):
    st.markdown("**Monthly ticket tax trends**")
    if not periods:
        st.info("Run the data preparation script to generate the monthly route metrics.")
        return
    matching = {row["report_month"]: row for row in rows if row["airline"] == airline}
    points = []
    segment = 0
    for period in periods:
        row = matching.get(period.isoformat())
        if not row or not int(row["tax_ticket_count"]):
            segment += 1
            continue
        tax = float(row["reported_tax_usd"])
        count = int(row["tax_ticket_count"])
        points.append({
            "Month": f"{period:%b %Y}", "Segment": segment,
            "Average tax (USD)": tax / count,
            "Tax share": tax / float(row["tax_eligible_fare_usd"]),
            "Tickets with tax data": count, "Positive fares": int(row["paid_tickets"]),
        })
    if not points:
        st.info("No monthly tax observations are available for this selection.")
        return

    first, last = periods[0], periods[-1]
    labels = [f"{period:%b %Y}" for period in periods]
    reporting_period = f"{first:%b %Y}" if first == last else f"{first:%b %Y}–{last:%b %Y}"
    st.caption(
        f"BTS reporting period: {reporting_period}. "
        "Both measures use positive fares with reported taxes. Missing months appear as gaps."
    )
    if len(points) == 1:
        st.caption("One month has usable tax data for this selection.")
    by_amount, by_share = st.columns(2)
    for column, field, title, display in (
        (by_amount, "Average tax (USD)", "Average tax per ticket", "$,.2f"),
        (by_share, "Tax share", "Taxes as a share of total fare", ".1%"),
    ):
        with column:
            st.markdown(f"**{title}**")
            show_chart(points, {
                "height": 225,
                "mark": {"type": "line", "point": {"filled": True, "size": 70}, "color": "#0f8a78"},
                "encoding": {
                    "x": {"field": "Month", "type": "ordinal", "title": None,
                          "scale": {"domain": labels},
                          "axis": {"labelAngle": 0, "labelOverlap": True}},
                    "y": {"field": field, "type": "quantitative", "axis": {"format": display, "tickCount": 5}},
                    "detail": {"field": "Segment", "type": "nominal"},
                    "tooltip": [
                        {"field": "Month", "type": "ordinal"},
                        {"field": field, "type": "quantitative", "format": display},
                        {"field": "Tickets with tax data", "type": "quantitative", "format": ","},
                        {"field": "Positive fares", "type": "quantitative", "format": ","},
                    ],
                },
            })


def show_route_deep_dive(route, rows, periods, monthly):
    if route is None:
        st.info("Select an origin and destination in Market Explorer.")
        return
    st.subheader(f"{route[0]} → {route[1]}")
    overall = {row["airline"]: row for row in rows if not row["purchase_window"]}
    if not overall:
        st.info("There are no fare details for the selected route.")
        return

    airlines = sorted(airline for airline in overall if airline)
    selected = st.selectbox("Operating airline", ["All airlines", *airlines])
    airline = "" if selected == "All airlines" else selected
    totals = overall[airline]
    fare = totals["median_paid_usd"]
    paid_count = int(totals["paid_tickets"])
    zero_count = int(totals["zero_fare_tickets"])
    st.markdown("**Fare economics**")
    value, median, volume = st.columns(3)
    value.metric(
        "Sample ticket value (USD)", f"${float(totals['ticket_value_usd']):,.2f}",
        help="Sum of the positive ticket amounts in this BTS sample, including reported taxes and fees.",
    )
    median.metric("Median paid fare", f"${float(fare):,.2f}" if fare else "—")
    volume.metric("Positive fares", f"{paid_count:,}")
    st.caption(
        f"{zero_count:,} reported $0 fares. Sample value includes taxes and fees and measures "
        "the ticket amounts in the BTS sample."
    )

    show_airline_shares(overall)

    show_monthly_tax_trend(periods, monthly, airline)

    show_tax_comparison(rows, airline)

    summary = [
        {
            "Purchase window": row["purchase_window"],
            "Median fare (USD)": float(row["median_paid_usd"]),
            "25th percentile": float(row["p25_usd"]),
            "75th percentile": float(row["p75_usd"]),
            "Positive fares": int(row["paid_tickets"]),
            "Sample ticket value (USD)": float(row["ticket_value_usd"]),
        }
        for row in rows
        if row["airline"] == airline
        and row["purchase_window"] not in ("", "Unknown")
        and int(row["paid_tickets"]) > 0
    ]
    st.caption("Price comparisons use positive fares. The chart uses documented purchase windows.")
    if not summary:
        st.info("There are no positive fares with a documented purchase window for this selection.")
        return

    st.markdown("**Fare distribution by purchase window**")
    st.caption("The line spans the middle 50% of positive fares. The dot marks the median.")
    window_axis = {"field": "Purchase window", "type": "nominal", "sort": WINDOWS}
    show_chart(summary, {
        "height": 180,
        "encoding": {"y": window_axis, "tooltip": [
            {"field": field, "type": "nominal" if field == "Purchase window" else "quantitative"}
            for field in summary[0]
        ]},
        "layer": [
            {"mark": {"type": "rule", "strokeWidth": 5, "color": "#82a9c5"},
             "encoding": {"x": {"field": "25th percentile", "type": "quantitative", "title": "Fare (USD)", "scale": {"zero": False}},
                          "x2": {"field": "75th percentile"}}},
            {"mark": {"type": "circle", "size": 110, "color": "#0f766e"},
             "encoding": {"x": {"field": "Median fare (USD)", "type": "quantitative", "title": "Fare (USD)", "scale": {"zero": False}}}},
        ],
    })
    with st.expander("Fare statistics by window"):
        st.dataframe(summary, hide_index=True, column_config={
            field: st.column_config.NumberColumn(format="dollar")
            for field in ("Median fare (USD)", "25th percentile", "75th percentile", "Sample ticket value (USD)")
        })


def show_benchmark_heatmap(heatmap):
    limit = max(1, max(abs(row["Difference (USD)"]) for row in heatmap))
    encoding = {
        "x": {"field": "Purchase window", "type": "nominal", "sort": WINDOWS, "axis": {"labelAngle": 0}},
        "y": {"field": "Airline", "type": "nominal"},
    }
    show_chart(heatmap, {
        "height": max(145, 34 * len({row["Airline"] for row in heatmap})),
        "layer": [
            {
                "mark": {"type": "rect", "cornerRadius": 4},
                "encoding": {
                    **encoding,
                    "color": {"field": "Difference (USD)", "type": "quantitative",
                              "scale": {"domain": [-limit, 0, limit], "range": ["#2563eb", "#ededed", "#b45309"]}},
                    "tooltip": [{"field": field, "type": kind} for field, kind in
                                [("Airline", "nominal"), ("Purchase window", "nominal"),
                                 ("Difference (USD)", "quantitative"), ("Paid tickets", "quantitative")]],
                },
            },
            {"mark": {"type": "text", "color": "#111827", "fontSize": 12},
             "encoding": {**encoding, "text": {"field": "Difference (USD)", "type": "quantitative", "format": "+.2f"}}},
        ],
    })


def show_monthly_carrier_fares(periods, rows):
    st.markdown("**Monthly carrier fares and sample size**")
    carriers = sorted({row["airline"] for row in rows if row["airline"] not in ("", "Unknown")})
    if not carriers:
        st.info("No monthly positive-fare samples with a known carrier are available for this route.")
        return
    selected = st.multiselect("Airlines in monthly comparison", carriers, default=carriers)
    if not selected:
        st.info("Select an airline to view its monthly fares.")
        return

    indexed = {(row["airline"], row["report_month"]): row for row in rows}
    series, fare_series = [], []
    for carrier in selected:
        volume_segment = fare_segment = 0
        for period in periods:
            row = indexed.get((carrier, period.isoformat()))
            if row is None:
                volume_segment += 1
                fare_segment += 1
                continue
            count = int(row["paid_tickets"])
            point = {
                "Airline": carrier, "Month": f"{period:%b %Y}", "Paid tickets": count,
                "Segment": volume_segment,
            }
            series.append(point)
            if count >= 50:
                fare_series.append({
                    **point, "Segment": fare_segment,
                    "Median paid fare (USD)": float(row["median_paid_usd"]),
                })
            else:
                fare_segment += 1

    st.caption("Monthly medians use positive fares. A fare point needs 50 tickets. Smaller samples still appear in the volume chart.")
    fare_column, volume_column = st.columns(2)
    for column, title, field, number_format, points in (
        (fare_column, "Median paid fare", "Median paid fare (USD)", "$,.0f", fare_series),
        (volume_column, "Sample size", "Paid tickets", ",d", series),
    ):
        with column:
            st.markdown(f"**{title}**")
            if not points:
                st.info("No month reaches 50 positive fares for the selected airlines.")
                continue
            tooltip = [{"field": "Airline"}, {"field": "Month"},
                       {"field": "Paid tickets", "type": "quantitative", "format": ",d"}]
            if field != "Paid tickets":
                tooltip.append({"field": field, "type": "quantitative", "format": "$,.2f"})
            show_chart(points, {
                "height": 235,
                "mark": {"type": "line", "point": {"filled": True, "size": 65}},
                "encoding": {
                    "x": {"field": "Month", "type": "ordinal", "title": None,
                          "scale": {"domain": [f"{period:%b %Y}" for period in periods]},
                          "axis": {"labelAngle": 0, "labelOverlap": True}},
                    "y": {"field": field, "type": "quantitative", "axis": {"format": number_format, "tickCount": 5}},
                    "color": {"field": "Airline", "type": "nominal", "scale": {"domain": selected}},
                    "detail": {"field": "Segment", "type": "nominal"},
                    "tooltip": tooltip,
                },
            })


def standardized_fare_comparison(by_airline, market):
    eligible = {airline: groups for airline, groups in by_airline.items() if len(groups) == len(WINDOWS)}
    if not eligible:
        return []
    route_total = sum(int(row["paid_tickets"]) for row in market.values())
    results = []
    for airline, groups in eligible.items():
        tickets = sum(int(row["paid_tickets"]) for row in groups.values())
        observed = sum(float(row["mean_paid_usd"]) * int(row["paid_tickets"]) for row in groups.values()) / tickets
        standardized = sum(
            float(row["mean_paid_usd"]) * int(market[window]["paid_tickets"])
            for window, row in groups.items()
        ) / route_total
        results.append({
            "Airline": airline, "Paid tickets": tickets, "Observed mean (USD)": observed,
            "Standardized mean (USD)": standardized, "Adjustment (USD)": standardized - observed,
        })
    return sorted(results, key=lambda row: -row["Standardized mean (USD)"])


def benchmark_takeaway(results, monthly, observed_carriers):
    def money(amount):
        return f"\${amount:,.2f}"

    if len(results) >= 2:
        peers = sorted(results, key=lambda row: (row["Observed mean (USD)"], row["Airline"]))
        low, high = peers[0], peers[-1]
        before = high["Observed mean (USD)"] - low["Observed mean (USD)"]
        after = high["Standardized mean (USD)"] - low["Standardized mean (USD)"]
        carrier_pair = f"{high['Airline']} and {low['Airline']}"
        if after < -0.005:
            return (
                f"{high['Airline']} had the higher observed mean by {money(before)}. "
                f"At the same booking-window mix, {low['Airline']} has the higher mean by {money(-after)}."
            )
        if round(before, 2) == round(after, 2):
            return f"The mean fare gap between {carrier_pair} is {money(before)} before and after standardization."
        verb = "narrows" if after < before else "widens"
        return (
            f"The mean fare gap between {carrier_pair} {verb} from **{money(before)}** "
            f"to **{money(abs(after))}** at the same booking-window mix."
        )

    for carrier in observed_carriers:
        airline = carrier["airline"]
        supported = sorted(
            (row for row in monthly if row["airline"] == airline and int(row["paid_tickets"]) >= 50),
            key=lambda row: row["report_month"],
        )
        if len(supported) >= 2:
            summary = "; ".join(
                f"{date.fromisoformat(row['report_month']):%b %Y} {money(float(row['median_paid_usd']))} "
                f"({int(row['paid_tickets']):,} tickets)"
                for row in (supported if len(supported) <= 3 else [supported[0], supported[-1]])
            )
            return f"**{airline} monthly median paid fare** • {summary}."

    if len(observed_carriers) == 1:
        row = observed_carriers[0]
        return (
            f"**{row['airline']}** is the only known operator with positive fares in the August sample. "
            f"Its median was **{money(float(row['median_paid_usd']))}** across {int(row['paid_tickets']):,} tickets."
        )

    return "August carrier samples are too small for a standardized comparison. Use the coverage table to see how many tickets support each booking window."


def show_airline_benchmark(route, rows, periods, monthly):
    if not route or not rows:
        st.info("Choose an origin and destination with fare details.")
        return
    st.subheader(f"{route[0]} → {route[1]}")
    window_rows = [row for row in rows if row["purchase_window"] in WINDOWS]
    market = {
        row["purchase_window"]: row for row in window_rows
        if not row["airline"] and int(row["paid_tickets"]) > 0
    }
    by_airline = {}
    heatmap = []
    for row in window_rows:
        airline, window = row["airline"], row["purchase_window"]
        count = int(row["paid_tickets"])
        if not airline or airline == "Unknown" or count < 50:
            continue
        by_airline.setdefault(airline, {})[window] = row
        heatmap.append({
            "Airline": airline, "Purchase window": window, "Paid tickets": count,
            "Difference (USD)": round(float(row["median_paid_usd"]) - float(market[window]["median_paid_usd"]), 2),
        })

    observed_carriers = [
        row for row in rows
        if row["airline"] not in ("", "Unknown") and not row["purchase_window"]
        and int(row["paid_tickets"]) > 0
    ]
    observed_carriers.sort(key=lambda row: -int(row["paid_tickets"]))
    if not observed_carriers:
        st.info("No positive fares with a known operating airline are available for this route.")
        return

    results = standardized_fare_comparison(by_airline, market)
    st.markdown("**Route takeaway**")
    st.info(benchmark_takeaway(results, monthly, observed_carriers))
    show_monthly_carrier_fares(periods, monthly)

    counts = {
        (row["airline"], row["purchase_window"]): int(row["paid_tickets"])
        for row in window_rows
    }
    coverage = [
        {
            "Airline": row["airline"],
            "Positive fares": int(row["paid_tickets"]),
            "Median paid fare (USD)": float(row["median_paid_usd"]),
            **{window: counts.get((row["airline"], window), 0) for window in WINDOWS},
        }
        for row in observed_carriers
    ]
    st.markdown("**Carrier coverage and observed fares**")
    st.caption("Booking-window columns show ticket counts. The overall median uses all positive fares for each operating airline.")
    st.dataframe(
        coverage, hide_index=True,
        column_config={"Median paid fare (USD)": st.column_config.NumberColumn(format="dollar")},
    )

    peer_windows = {
        window for window in WINDOWS
        if sum(window in groups for groups in by_airline.values()) >= 2
    }
    if peer_windows:
        st.markdown("**Median fare difference from the route**")
        st.caption("Each cell compares a carrier with the route median in the same booking window. Windows need two carriers with at least 50 positive fares each.")
        show_benchmark_heatmap([row for row in heatmap if row["Purchase window"] in peer_windows])
    else:
        if len(observed_carriers) == 1:
            st.info(f"Only {observed_carriers[0]['airline']} has positive fares with a known operator on this route. "
                    "The booking-window figures below describe the route sample.")
        else:
            st.info("No booking window has two carriers with at least 50 positive fares each. "
                    "The booking-window figures below describe the route sample.")
        if market:
            st.markdown("**Observed route fares by booking window**")
            st.dataframe([
                {
                    "Purchase window": window, "Positive fares": int(market[window]["paid_tickets"]),
                    "Median paid fare (USD)": float(market[window]["median_paid_usd"]),
                }
                for window in WINDOWS if window in market
            ], hide_index=True,
                column_config={"Median paid fare (USD)": st.column_config.NumberColumn(format="dollar")})
        return

    st.markdown("**Mean fare at the same booking mix**")
    if len(results) < 2:
        st.info(f"{len(results)} carriers qualify. Standardization needs two carriers with at least 50 positive fares in each of the three booking windows.")
        return
    airline_axis = {
        "field": "Airline", "type": "nominal",
        "sort": [row["Airline"] for row in results],
        "scale": {"type": "band", "paddingInner": 0.35},
    }
    observed_field = "Observed mean (USD)"
    standardized_field = "Standardized mean (USD)"
    fare_axis = {"type": "quantitative", "title": "Mean fare (USD)",
                 "scale": {"zero": False}, "axis": {"format": "$,.0f", "tickCount": 8}}
    show_chart(results, {
        "height": 130 + len(results) * 37,
        "encoding": {"y": airline_axis},
        "layer": [
            {
                "mark": {"type": "rule", "strokeWidth": 2, "color": "#91a4b8"},
                "encoding": {"x": {"field": observed_field, **fare_axis},
                             "x2": {"field": standardized_field}},
            },
            {
                "transform": [{"fold": [observed_field, standardized_field],
                               "as": ["Fare basis", "Mean fare"]}],
                "mark": {"type": "point", "filled": True, "size": 115, "opacity": 1,
                         "stroke": "#eef5fa", "strokeWidth": 1},
                "encoding": {
                    "x": {"field": "Mean fare", **fare_axis},
                    "color": {"field": "Fare basis", "type": "nominal",
                              "scale": {"domain": [observed_field, standardized_field],
                                        "range": ["#4678ae", "#0f8a78"]},
                              "legend": {"title": None, "orient": "top"}},
                    "shape": {"field": "Fare basis", "type": "nominal",
                              "scale": {"domain": [observed_field, standardized_field],
                                        "range": ["circle", "diamond"]},
                              "legend": None},
                    "tooltip": [
                        {"field": "Airline", "type": "nominal"},
                        {"field": "Fare basis", "type": "nominal"},
                        {"field": "Mean fare", "type": "quantitative", "format": "$,.2f"},
                        {"field": "Adjustment (USD)", "type": "quantitative", "format": "+.2f"},
                        {"field": "Paid tickets", "type": "quantitative", "format": ","},
                    ],
                },
            },
        ],
    })
    st.caption("Every carrier receives the route’s booking-window weights. Cabin mix, fare rules and travel dates can still affect the comparison.")
    with st.expander("Exact fares and sample counts"):
        st.dataframe(results, hide_index=True, column_config={
            field: st.column_config.NumberColumn(format="dollar")
            for field in (observed_field, standardized_field, "Adjustment (USD)")
        })


def show_explorer():
    st.caption("August 2026 market snapshot · Nonstop, one-way tickets · Prices in USD, including taxes and fees")

    markets = load_markets()
    demo_route = next((row for row in markets if (row["origin"], row["destination"]) == ("JFK", "LAX")), None)
    if demo_route is not None:
        st.button(
            "Try JFK → LAX", on_click=select_demo_route,
            args=(500 if int(demo_route["paid_tickets"]) >= 500 else 0,),
            help="Load JFK → LAX in Market Explorer and link both analysis tabs to that route.",
        )

    explorer, deep_dive, benchmark = st.tabs(["Market Explorer", "Route Deep Dive", "Airline Benchmark"])
    with explorer:
        explorer_route = show_market_explorer(markets)
    with deep_dive:
        route = select_analysis_route(markets, explorer_route, prefix="deep_dive", linked_view="Market Explorer")
        rows = route_rows(route)
        periods, monthly = monthly_route_rows(route)
        show_route_deep_dive(route, rows, periods, monthly)
    with benchmark:
        benchmark_route = select_analysis_route(markets, route, prefix="benchmark", linked_view="Route Deep Dive")
        if benchmark_route == route:
            show_airline_benchmark(route, rows, periods, monthly)
        else:
            benchmark_periods, benchmark_monthly = monthly_route_rows(benchmark_route)
            show_airline_benchmark(benchmark_route, route_rows(benchmark_route), benchmark_periods, benchmark_monthly)

    st.caption("Source [BTS DB1C Origin and Destination Survey](https://www.bts.gov/topics/airlines-and-airports/origin-and-destination-survey-data-product).")


st.set_page_config(layout="wide")
page = st.navigation([
    st.Page(show_explorer, title="Flight Fare Explorer", default=True),
    st.Page("dashboard_documentation.py", title="Documentation", url_path="documentation"),
], position="top")

title, theme = st.columns([5, 1], vertical_alignment="center")
with title:
    st.title(page.title)
with theme:
    dark_mode = st.toggle("Dark mode", value=st.context.theme.type == "dark", key="dark_mode")
apply_dashboard_theme(dark_mode)
page.run()
