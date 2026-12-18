"""Streamlit dashboard over the gold layer.  Run:  streamlit run app/dashboard.py"""

from pathlib import Path

import duckdb
import plotly.express as px
import streamlit as st

GOLD = Path(__file__).resolve().parents[1] / "data" / "gold"
st.set_page_config(page_title="London bike hire & weather", page_icon="🚲", layout="wide")


@st.cache_data
def load():
    con = duckdb.connect()
    g = lambda t: f"read_parquet('{(GOLD / t).as_posix()}.parquet')"
    hourly = con.execute(f"""
        SELECT f.*, d.date, d.day_name, d.is_working_day, d.month_name, d.month_num, d.year_month, d.season, d.event
        FROM {g("fact_hourly_demand")} f JOIN {g("dim_date")} d USING (date_key)""").df()
    stations = con.execute(f"""
        SELECT s.station_name, s.area, s.lat, s.lon, SUM(f.departures) departures, SUM(f.arrivals) arrivals,
               SUM(f.net_flow) net_flow, MIN(d.date) first_day, MAX(d.date) last_day
        FROM {g("fact_station_daily")} f JOIN {g("dim_station")} s USING (station_key) JOIN {g("dim_date")} d USING (date_key)
        WHERE s.lat IS NOT NULL GROUP BY ALL""").df()
    station_daily = con.execute(f"""
        SELECT d.date, s.station_name, f.departures, f.arrivals, f.net_flow
        FROM {g("fact_station_daily")} f JOIN {g("dim_station")} s USING (station_key) JOIN {g("dim_date")} d USING (date_key)""").df()
    return hourly, stations, station_daily


hourly, stations, station_daily = load()

st.title("🚲 London bike hire & weather")
st.caption("Santander Cycles journeys (TfL) joined to hourly Open-Meteo weather · Jun 2025 – May 2026 · medallion lakehouse in DuckDB")

with st.sidebar:
    st.header("Filters")
    months = list(hourly.sort_values("year_month")["year_month"].unique())
    rng = st.select_slider("Months", options=months, value=(months[0], months[-1]))
    day_type = st.radio("Day type", ["All days", "Working days", "Weekends & bank holidays"])
    excl = st.checkbox("Exclude event days (Tube strike, data gap)", value=True)

h = hourly[(hourly["year_month"] >= rng[0]) & (hourly["year_month"] <= rng[1])]
if day_type == "Working days":
    h = h[h["is_working_day"]]
elif day_type.startswith("Weekends"):
    h = h[~h["is_working_day"]]
if excl:
    h = h[h["event"].isna()]

daily = (
    h.groupby("date")
    .agg(hires=("hires", "sum"), temp=("temp_c", "mean"), rain=("precip_mm", "sum"), event=("event", "first"))
    .reset_index()
)
c1, c2, c3, c4 = st.columns(4)
c1.metric("Journeys", f"{h['hires'].sum():,}")
c2.metric("Average per day", f"{daily['hires'].mean():,.0f}")
c3.metric("Busiest day", f"{daily['hires'].max():,}", str(daily.loc[daily["hires"].idxmax(), "date"])[:10])
c4.metric("E-bike share", f"{(h['ebike_share'] * h['hires']).sum() / h['hires'].sum():.1%}")

tab1, tab2, tab3, tab4 = st.tabs(["Demand over time", "Weather effect", "Time of day", "Stations"])

with tab1:
    fig = px.line(daily, x="date", y="hires", labels={"hires": "Hires per day", "date": ""})
    fig.add_bar(x=daily["date"], y=daily["rain"] * 400, name="Rain (mm × 400)", marker_color="rgba(76,114,176,0.3)", yaxis="y")
    st.plotly_chart(fig, use_container_width=True)
    ev = hourly[hourly["event"].notna()].groupby(["date", "event"])["hires"].sum().reset_index()
    with st.expander("Event days flagged by the pipeline"):
        st.dataframe(ev, hide_index=True)

with tab2:
    a, b = st.columns(2)
    fig = px.scatter(
        daily,
        x="temp",
        y="hires",
        trendline="lowess",
        labels={"temp": "Average temperature (°C)", "hires": "Hires per day"},
        title="Warmer days, more riders",
    )
    a.plotly_chart(fig, use_container_width=True)
    x = h[(h["hour"] >= 7) & (h["hour"] <= 21)].copy()
    dry = x[x["precip_mm"] == 0].groupby(["hour", "is_working_day", "month_num"])["hires"].mean().rename("dry")
    x = x.join(dry, on=["hour", "is_working_day", "month_num"])
    r = (
        x[x["precip_mm"] > 0]
        .groupby("rain_band")
        .apply(lambda d: d["hires"].sum() / d["dry"].sum() - 1, include_groups=False)
        .reset_index(name="change")
    )
    r = r.set_index("rain_band").reindex(["Light rain", "Moderate rain", "Heavy rain"]).dropna().reset_index()
    fig = px.bar(
        r,
        x="rain_band",
        y="change",
        text_auto=".0%",
        title="Hires vs comparable dry hours (same hour, day type, month)",
        labels={"rain_band": "", "change": ""},
    )
    fig.update_yaxes(tickformat=".0%")
    b.plotly_chart(fig, use_container_width=True)

with tab3:
    prof = h.groupby(["hour", "is_working_day"])["hires"].mean().reset_index()
    prof["Day type"] = prof["is_working_day"].map({True: "Working day", False: "Weekend / bank holiday"})
    st.plotly_chart(
        px.line(
            prof, x="hour", y="hires", color="Day type", markers=True, labels={"hires": "Average hires per hour", "hour": "Hour of day"}
        ),
        use_container_width=True,
    )
    heat = (
        h.groupby(["day_name", "hour"])["hires"]
        .mean()
        .unstack()
        .reindex(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
    )
    st.plotly_chart(
        px.imshow(heat, aspect="auto", color_continuous_scale="Blues", labels={"color": "Hires/hour", "x": "Hour", "y": ""}),
        use_container_width=True,
    )

with tab4:
    sd = station_daily[(station_daily["date"].astype(str).str[:7] >= rng[0]) & (station_daily["date"].astype(str).str[:7] <= rng[1])]
    agg = (
        sd.groupby("station_name")[["departures", "arrivals", "net_flow"]]
        .sum()
        .reset_index()
        .merge(stations[["station_name", "area", "lat", "lon"]], on="station_name")
    )
    fig = px.scatter_map(
        agg,
        lat="lat",
        lon="lon",
        size="departures",
        color="net_flow",
        color_continuous_scale="RdBu",
        range_color=(-agg["net_flow"].abs().quantile(0.95), agg["net_flow"].abs().quantile(0.95)),
        hover_name="station_name",
        zoom=11,
        height=550,
        map_style="carto-positron",
        labels={"net_flow": "Arrivals − departures"},
    )
    st.plotly_chart(fig, use_container_width=True)
    a, b = st.columns(2)
    a.subheader("Busiest stations")
    a.dataframe(agg.nlargest(10, "departures")[["station_name", "departures"]], hide_index=True)
    b.subheader("Biggest imbalance")
    b.dataframe(
        agg.reindex(agg["net_flow"].abs().sort_values(ascending=False).index).head(10)[["station_name", "net_flow"]], hide_index=True
    )
