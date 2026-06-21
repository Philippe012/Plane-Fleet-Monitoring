"""
Layer 2d — GIS & Spatial Analysis
===================================
Produces interactive maps using folium:
  1. Failure heatmap (origin airports)
  2. Flight paths coloured by failure rate
  3. Route risk zones
 
Input:  data/processed/flights_clean.csv
Output: dashboard/maps/failure_heatmap.html
        dashboard/maps/flight_paths.html
        powerbi_exports/20_route_geo.csv
"""

import pandas as pd
import numpy as np
import folium
from folium.plugins import HeatMap, MarkerCluster
from pathlib import Path
from loguru import logger

BASE = Path(__file__).parent.parent
CLEAN = BASE / "data" / "processed" / "flights_clean.csv"
MAPS = BASE / "dashboard" / "maps"
PBI = BASE / "powerbi_exports"
MAPS.mkdir(parents=True, exist_ok=True)

logger.info("Loading...")
NEEDED_COLS = [
    "id", "origin", "dest", "route", "carrier", "name",
    "origin_lat", "origin_lon", "dest_lat", "dest_lon",
    "dep_delay", "arr_delay", "is_failure", "is_cancelled",
    "is_on_time", "distance", "flight_status", "speed_mph"
]
df = pd.read_csv(CLEAN, usecols=lambda c: c in NEEDED_COLS)

# Keep only rows with full coords
geo = df.dropna(subset=["origin_lat", "origin_lon", "dest_lat", "dest_lon"]).copy()
logger.info(f"Geo-enabled rows: {len(geo)}")

# 1. Failure heatmap (by origin airport)
logger.info("Building failure heatmap...")
origin_stats = (geo.groupby(["origin", "origin_lat", "origin_lon"]).agg(
    flights = ("id", "count"),
    failures = ("is_failure", "sum"),
    cancelled = ("is_cancelled", "sum"),
    avg_delay = ("dep_delay", "mean"),
).reset_index())

origin_stats["failure_rate"] = (origin_stats["failures"] / origin_stats["flights"] * 100).round(2)

# Heat data: weight by failure count
heat_data = []
for _, row in origin_stats.iterrows():
    for _ in range(int(row["failures"])):
        lat = row["origin_lat"] + np.random.normal(0, 0.05)
        lon = row["origin_lon"] + np.random.normal(0, 0.05)
        heat_data.append([lat, lon, 1])
        

m_heat = folium.Map(
    location=[40.0, -90.0],
    zoom_start=5,
    tiles="CartoDB dark_matter"
)

HeatMap(
    heat_data,
    radius=20,
    blur=15,
    gradient={"0.2":"blue","0.5":"lime","0.8":"orange","1.0":"red"},
    name="Failure Heatmap"
).add_to(m_heat)

# add airport markers
for _, row in origin_stats.iterrows():
    folium.CircleMarker(
        location=[row["origin_lat"], row["origin_lon"]],
        radius=12,
        color="white",
        fill=True,
        fill_color="red" if row["failure_rate"] > 10 else "orange",
        fill_opacity=0.9,
        popup=folium.Popup(
            f"""<b>{row['origin']}</b><br>
            Flights: {row['flights']:,}<br>
            Failures: {row['failures']:,}<br>
            Failure rate: {row['failure_rate']}%<br>
            Avg delay: {row['avg_delay']:.1f} min""",
            max_width=200
        ),
        tooltip=f"{row['origin']} – {row['failure_rate']}% failure rate"
    ).add_to(m_heat)
    
folium.LayerControl().add_to(m_heat)
m_heat.save(MAPS / "failure_heatmap.html")
logger.success(f"Failure heatmap → {MAPS}/failure_heatmap.html")

# 2. FLIGHT PATHS coloured by failure rate
logger.info("Building flight path map ...")
route_stats = (geo.groupby(["route", "origin", "dest", "origin_lat", "origin_lon", "dest_lat", "dest_lon"]).agg(
        flights = ("id", "count"),
        failures = ("is_failure", "sum"),
        cancelled = ("is_cancelled", "sum"),
        avg_delay = ("dep_delay", "mean"),
        avg_speed = ("speed_mph", "mean"),  
    ).reset_index()
)

route_stats["failure_rate"] = (route_stats["failures"] / route_stats["flights"] * 100).round(2)
route_stats = route_stats[route_stats["flights"] >= 30]
 
def rate_to_color(rate):
    if rate < 5:   return "#00cc44"   
    elif rate < 10: return "#ffaa00"  
    elif rate < 20: return "#ff5500"  
    else:           return "#cc0000"  
 
m_paths = folium.Map(
    location=[39.5, -98.0],
    zoom_start=4,
    tiles="CartoDB positron"
)

for _, row in route_stats.iterrows():
    color = rate_to_color(row["failure_rate"])
    weight = max(1, min(5, row["flights"] // 500))
    folium.PolyLine(
        locations=[
            [row["origin_lat"], row["origin_lon"]],
            [row["dest_lat"],   row["dest_lon"]]
        ],
        color=color,
        weight=weight,
        opacity=0.7,
        tooltip=f"{row['route']} | {row['flights']:,} flights | {row['failure_rate']}% fail"
    ).add_to(m_paths)
    
# Origin airport clusters
mc = MarkerCluster(name="Airports").add_to(m_paths)
for _, row in origin_stats.iterrows():
    folium.Marker(
        location=[row["origin_lat"], row["origin_lon"]],
        popup=f"{row['origin']} — {row['failure_rate']}% failure rate",
        icon=folium.Icon(color="red" if row["failure_rate"]>10 else "blue", icon="plane", prefix="fa")
    ).add_to(mc)
    
# Legend
legend = """
<div style="position:fixed;bottom:30px;left:30px;z-index:999;background:white;
            padding:12px;border-radius:8px;font-family:Arial;font-size:12px;
            box-shadow:2px 2px 6px rgba(0,0,0,0.3)">
  <b>Route Failure Rate</b><br>
  <span style="color:#00cc44">■</span> &lt;5% — Low risk<br>
  <span style="color:#ffaa00">■</span> 5–10% — Medium<br>
  <span style="color:#ff5500">■</span> 10–20% — High<br>
  <span style="color:#cc0000">■</span> &gt;20% — Critical
</div>"""
m_paths.get_root().html.add_child(folium.Element(legend))
folium.LayerControl().add_to(m_paths)
m_paths.save(MAPS / "flight_paths.html")
logger.success(f"Flight paths → {MAPS}/flight_paths.html")
 
# ── 3. Export route geo data for Power BI map visual
route_stats.to_csv(PBI / "20_route_geo.csv", index=False)
logger.success(f"Route geo → {PBI}/20_route_geo.csv")
 
print(f"""
    GIS analysis complete.
   Maps (open in browser):
     dashboard/maps/failure_heatmap.html
     dashboard/maps/flight_paths.html
   Power BI:
     powerbi_exports/20_route_geo.csv
   Routes mapped: {len(route_stats):,}
""")
 