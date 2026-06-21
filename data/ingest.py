import pandas as pd
import numpy as np
import sqlite3
import calendar
from pathlib import Path
from loguru import logger

BASE = Path(__file__).parent.parent
RAW = BASE / "data" / "preprocessed" / "flights.csv"
PROC = BASE / "data"/"processed"
CLEAN = PROC / "flights_clean.csv"
DB = PROC / "flights.db"
PROC.mkdir(parents=True, exist_ok=True)

# Airport lat/lon for GIS layer

AIRPORT_COORDS = {
    "EWR": (40.6895, -74.1745, "Newark Liberty International"),
    "LGA": (40.7772, -73.8726, "LaGuardia Airport"),
    "JFK": (40.6413, -73.7781, "John F. Kennedy International"),
}

# Top-25 destination coords (covers ~80% of flights in dataset)
DEST_COORDS = {
    "IAH":(29.9902,-95.3368),"MIA":(25.7959,-80.2870),"BQN":(18.4949,-67.1294),
    "ATL":(33.6407,-84.4277),"ORD":(41.9742,-87.9073),"FLL":(26.0726,-80.1527),
    "IAD":(38.9531,-77.4565),"MCO":(28.4312,-81.3081),"PBI":(26.6832,-80.0956),
    "TPA":(27.9755,-82.5332),"LAX":(33.9425,-118.408),"SFO":(37.6213,-122.379),
    "DFW":(32.8998,-97.0403),"BOS":(42.3656,-71.0096),"LAS":(36.0840,-115.153),
    "MSP":(44.8848,-93.2223),"DTW":(42.2124,-83.3534),"RSW":(26.5362,-81.7552),
    "SJU":(18.4373,-66.0041),"PHX":(33.4373,-112.008),"CLT":(35.2140,-80.9431),
    "DEN":(39.8561,-104.674),"SEA":(47.4502,-122.309),"SLC":(40.7884,-111.977),
    "MSY":(29.9934,-90.2580),"BWI":(39.1754,-76.6682),"RDU":(35.8776,-78.7875),
    "HOU":(29.6454,-95.2789),"PHL":(39.8719,-75.2411),"MDW":(41.7868,-87.7522),
    "STL":(38.7487,-90.3700),"BNA":(36.1263,-86.6774),"MKE":(42.9472,-87.8966),
    "SAN":(32.7338,-117.190),"SMF":(38.6954,-121.591),"AUS":(30.1975,-97.6664),
    "CVG":(39.0489,-84.6678),"CLE":(41.4117,-81.8498),"IND":(39.7173,-86.2944),
    "CMH":(39.9980,-82.8919),"PDX":(45.5887,-122.597),"OAK":(37.7213,-122.221),
    "SNA":(33.6762,-117.868),"HNL":(21.3187,-157.922),"ANC":(61.1743,-149.996),
}

logger.info(f"Loading {RAW}...")
df = pd.read_csv(RAW)
logger.info(f"Raw: {df.shape[0]:,} rows * {df.shape[1]} cols")


df["dep_datetime_ts"] = pd.to_datetime(df["dep_datetime_ts"])
df["arr_datetime_ts"] = pd.to_datetime(df["arr_datetime_ts"])
df["hour"] = df["dep_datetime_ts"].dt.hour
df["month"] = df["dep_datetime_ts"].dt.month
df["day"] = df["dep_datetime_ts"].dt.day
df["year"] = df["dep_datetime_ts"].dt.year
df["date"] = df["dep_datetime_ts"].dt.date



# Outcome flags
df["is_cancelled"] = (df["arr_delay"].isna()).astype(int)
df["is_on_time"] = ((df["arr_delay"].fillna(9999) <= 15) & (df["arr_delay"].notna())).astype(int)
df["is_delayed"] = ((df["arr_delay"].fillna(0) > 15) & (df["arr_delay"].notna())).astype(int)
df["mission_success"] = (df["is_cancelled"] == 0).astype(int)


# Delay saverity (maps to "Error severity" in fleet context)
def severity(row):
    dep_d = row["dep_delay"]
    if pd.isna(dep_d):
        return "MISSION_ABORTED"
    elif dep_d <= 0:
        return "NOMINAL"
    elif dep_d <= 15:
        return "MINOR_ANOMALY"
    elif dep_d <= 60:
        return "MODERATE_ANOMALY"
    elif dep_d <= 180:
        return "SEVERE_ANOMALY"
    else:
        return "CRITICAL_FAILURE"
    
df["error_severity"] = df.apply(severity, axis=1)


# Speed (missiion performance metric)
df["speed_mph"] = df["speed_kts"] * 1.15078 

# Efficiency score
median_spd = df["speed_mph"].median()
df["expected_air_time"] = (df["distance"] / median_spd * 60).round(1)
df["efficiency_score"]  = np.where(
    df["air_time"].notna(),
    ((df["expected_air_time"] - df["air_time"]) / df["expected_air_time"] * 100).round(2), np.nan
)

# Time dimensions
def time_of_day(h):
    if h < 6: return "NIGHT"
    elif h < 12: return "MORNING"
    elif h < 17: return "AFTERNOON"
    elif h < 21: return "EVENING"
    else: return "NIGHT"
    
df["time_of_day"] = df["hour"].apply(time_of_day)
season_map = {12:"WINTER",1:"WINTER",2:"WINTER",3:"SPRING",4:"SPRING",5:"SPRING",
              6:"SUMMER",7:"SUMMER",8:"SUMMER",9:"FALL",10:"FALL",11:"FALL"}
df["season"] = df["month"].map(season_map)
df["month_name"] = df["month"].apply(lambda m: calendar.month_abbr[m])
df["route"] = df["origin"] + "->" + df["dest"]
df["week_of_year"] = df["dep_datetime_ts"].dt.isocalendar().week.astype(int)

# GPS coardinates
df["origin_lat"] = df["origin"].map(lambda x: AIRPORT_COORDS.get(x, (None,None,None))[0])
df["origin_lon"] = df["origin"].map(lambda x: AIRPORT_COORDS.get(x, (None,None,None))[1])
df["dest_lat"]   = df["dest"].map(lambda x: DEST_COORDS.get(x, (None,None))[0])
df["dest_lon"]   = df["dest"].map(lambda x: DEST_COORDS.get(x, (None,None))[1])

# Failure flag (for MTBF) - Cancelled flights or delay > 60 min
df["is_failure"] = (
    (df["is_cancelled"] == 1) | (df["dep_delay"].fillna(0) > 60)
).astype(int)

# DQ flags
df["dq_missing_plane"] = df["tailnum"].isna().astype(int)
df["dq_missing_arr"] = df["arr_datetime_ts"].isna().astype(int)
df["dq_extreme_delay"] = (df["dep_delay"].fillna(0) > 500).astype(int)

# Save
df.to_csv(CLEAN, index=False)
logger.success(f"Saved -> {CLEAN} shape={df.shape}")


# SQLite (snowflake-equivalent layers)
conn = sqlite3.connect(DB)
df.to_sql("flights", conn, if_exists="replace", index=False)

# Dim_carriers
carriers = df[["carrier", "name"]].drop_duplicates().reset_index(drop=True)
carriers.to_sql("dim_carriers", conn, if_exists="replace", index=False)

# Dim_airports
airports = pd.DataFrame([
    {"airport_code": k, "airport_name":v[2], "lat": v[0], "lon":v[1]}
    for k,v in AIRPORT_COORDS.items()
]) 
airports.to_sql("dim_airports", conn, if_exists="replace", index=False)

# Monthly summary materialized table
monthly = (df.groupby(["year","month","month_name","carrier"])
    .agg(
        total_flights  =("id","count"),
        cancelled      =("is_cancelled","sum"),
        on_time        =("is_on_time","sum"),
        delayed        =("is_delayed","sum"),
        failures       =("is_failure","sum"),
        avg_dep_delay  =("dep_delay","mean"),
        avg_arr_delay  =("arr_delay","mean"),
        avg_air_time   =("air_time","mean"),
        avg_speed      =("speed_mph","mean"),
        total_distance =("distance","sum"),
    ).reset_index()
)
monthly["on_time_rate"]      = (monthly["on_time"]    / monthly["total_flights"] * 100).round(2)
monthly["cancel_rate"]       = (monthly["cancelled"]  / monthly["total_flights"] * 100).round(2)
monthly["failure_rate"]      = (monthly["failures"]   / monthly["total_flights"] * 100).round(2)
monthly.to_sql("monthly_summary", conn, if_exists="replace", index=False)

# Index for query speed
conn.execute("CREATE INDEX IF NOT EXISTS idx_carrier ON flights(carrier)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_origin ON flights(origin)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_route ON flights(route)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_month ON flights(month)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_severity ON flights(error_severity)")
conn.execute("CREATE INDEX IF NOT EXISTS idx_drone ON flights(tailnum)")
conn.commit()
conn.close()
logger.success(f"Saved -> {DB}")


print(f"""
    Ingest complete
    Rows            : {len(df):,}
    Cancelled       : {df['is_cancelled'].sum():,} ({df['is_cancelled'].mean()*100:.1f}%)
    On-time ≤15 min : {df['is_on_time'].sum():,}  ({df['is_on_time'].mean()*100:.1f}%)
    Failures        : {df['is_failure'].sum():,}  ({df['is_failure'].mean()*100:.1f}%)
    Unique planes   : {df['tailnum'].nunique():,}
    Routes          : {df['route'].nunique():,}
    Carriers        : {df['carrier'].nunique():,}
""")