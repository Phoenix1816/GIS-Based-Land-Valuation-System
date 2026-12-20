from __future__ import annotations

import random

import folium
import pandas as pd
import streamlit as st
from folium.plugins import Fullscreen
from streamlit_folium import st_folium


# ============================================================
# NEXUS GIS | PUBLIC DEMO
# Synthetic data only - no real listings or parcel records.
# ============================================================

st.set_page_config(
    page_title="NEXUS GIS | Public Demo",
    page_icon="🌍",
    layout="wide",
)

CENTER = [39.7900, 32.8000]
RANDOM_SEED = 42


@st.cache_data
def create_demo_data() -> pd.DataFrame:
    rng = random.Random(RANDOM_SEED)

    neighborhoods = [
        "Merkez Demo",
        "Kuzey Demo",
        "Güney Demo",
        "Batı Demo",
        "Doğu Demo",
    ]

    zoning_types = ["Konut", "Ticari", "Tarla", "Karma"]
    rows = []

    for i in range(1, 101):
        lat = CENTER[0] + rng.uniform(-0.075, 0.075)
        lon = CENTER[1] + rng.uniform(-0.095, 0.095)

        neighborhood = rng.choice(neighborhoods)
        zoning = rng.choice(zoning_types)
        area = rng.randint(250, 5000)

        zoning_factor = {
            "Konut": 1.35,
            "Ticari": 1.75,
            "Tarla": 0.55,
            "Karma": 1.15,
        }[zoning]

        location_factor = rng.uniform(0.85, 1.20)
        illustrative_unit_value = (
            2500 * zoning_factor * location_factor
        )

        rows.append(
            {
                "demo_id": f"DEMO-{i:03d}",
                "neighborhood": neighborhood,
                "zoning": zoning,
                "area_m2": area,
                "illustrative_unit_value": round(
                    illustrative_unit_value, 2
                ),
                "latitude": lat,
                "longitude": lon,
            }
        )

    return pd.DataFrame(rows)


df = create_demo_data()


# ============================================================
# HEADER
# ============================================================

st.title("🌍 NEXUS GIS | Land Valuation")
st.caption(
    "GIS and Machine Learning Based Land Parcel Valuation "
    "| Public Demonstration"
)

st.warning(
    "DEMO MODE: All displayed locations, records and values are "
    "synthetic examples generated for software demonstration. "
    "They are not real listings, cadastral parcels, market prices "
    "or machine-learning predictions."
)

st.info(
    "Study area reference: Gölbaşı, Ankara, Türkiye. "
    "Map markers are randomly generated around the study area "
    "and do not represent actual property locations."
)


# ============================================================
# SIDEBAR FILTERS
# ============================================================

st.sidebar.header("Demo Filters")

neighborhood_options = sorted(df["neighborhood"].unique())

selected_neighborhoods = st.sidebar.multiselect(
    "Neighborhood",
    neighborhood_options,
    default=neighborhood_options,
)

zoning_options = sorted(df["zoning"].unique())

selected_zoning = st.sidebar.multiselect(
    "Zoning status",
    zoning_options,
    default=zoning_options,
)

min_area = int(df["area_m2"].min())
max_area = int(df["area_m2"].max())

area_range = st.sidebar.slider(
    "Land area (m²)",
    min_value=min_area,
    max_value=max_area,
    value=(min_area, max_area),
)

filtered = df[
    df["neighborhood"].isin(selected_neighborhoods)
    & df["zoning"].isin(selected_zoning)
    & df["area_m2"].between(area_range[0], area_range[1])
].copy()


# ============================================================
# METRICS
# ============================================================

col1, col2, col3, col4 = st.columns(4)

col1.metric("Demo Records", len(filtered))
col2.metric(
    "Average Area",
    f"{filtered['area_m2'].mean():,.0f} m²"
    if not filtered.empty else "—",
)
col3.metric(
    "Average Illustrative Value",
    f"{filtered['illustrative_unit_value'].mean():,.0f} TL/m²"
    if not filtered.empty else "—",
)
col4.metric("Zoning Categories", filtered["zoning"].nunique())


# ============================================================
# MAP
# ============================================================

st.subheader("Interactive Demo Map")

if filtered.empty:
    st.warning("No records match the selected filters.")
else:
    map_object = folium.Map(
        location=CENTER,
        zoom_start=11,
        tiles="OpenStreetMap",
        control_scale=True,
    )

    colors = {
        "Konut": "blue",
        "Ticari": "red",
        "Tarla": "green",
        "Karma": "purple",
    }

    for _, row in filtered.iterrows():
        popup_text = (
            f"<b>{row['demo_id']}</b><br>"
            f"Neighborhood: {row['neighborhood']}<br>"
            f"Zoning: {row['zoning']}<br>"
            f"Area: {row['area_m2']:,} m²<br>"
            f"Illustrative value: "
            f"{row['illustrative_unit_value']:,.0f} TL/m²"
        )

        folium.CircleMarker(
            location=[row["latitude"], row["longitude"]],
            radius=6,
            color=colors[row["zoning"]],
            fill=True,
            fill_color=colors[row["zoning"]],
            fill_opacity=0.8,
            tooltip=row["demo_id"],
            popup=folium.Popup(popup_text, max_width=300),
        ).add_to(map_object)

    Fullscreen(position="topright").add_to(map_object)

    folium.LayerControl().add_to(map_object)

    st_folium(
        map_object,
        width=None,
        height=580,
        returned_objects=[],
    )


# ============================================================
# DATA TABLE
# ============================================================

st.subheader("Demo Dataset")

display_df = filtered[
    [
        "demo_id",
        "neighborhood",
        "zoning",
        "area_m2",
        "illustrative_unit_value",
    ]
].rename(
    columns={
        "demo_id": "Demo ID",
        "neighborhood": "Neighborhood",
        "zoning": "Zoning",
        "area_m2": "Area (m²)",
        "illustrative_unit_value": "Illustrative Value (TL/m²)",
    }
)

st.dataframe(
    display_df,
    use_container_width=True,
    hide_index=True,
)

csv_data = display_df.to_csv(index=False).encode("utf-8")

st.download_button(
    "Download synthetic demo data",
    data=csv_data,
    file_name="nexus_gis_synthetic_demo.csv",
    mime="text/csv",
)

# ============================================================
# FOOTER
# ============================================================

st.divider()

st.caption(
    "NEXUS GIS | CME434 GIS Project | Karabük University"
)

st.caption(
    "This public demo uses synthetic data only. "
    "It does not provide official property valuation."
)
