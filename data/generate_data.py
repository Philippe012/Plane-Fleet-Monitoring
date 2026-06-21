import pandas as pd
import numpy as np
import sqlite3
import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
RAW_PATH = BASE_DIR / "raw" / "flights.csv"
OUT_DIR = Path("preprocessed")
OUT_DIR.mkdir(parents=True, exist_ok=True)


SEED = 42
rng = np.random.default_rng(SEED)

# 1. Load raw fligts
print("Loading raw flights data...")
df = pd.read_csv(RAW_PATH)
print(f"Loaded {len(df):,} rows, {df.columns.tolist()}")

# 2. Clean and parse timestamps
df = df.dropna(subset=["dep_time", "arr_time"]).copy()
df["date"] = pd.to_datetime(df[["year", "month", "day"]].rename(columns={"year":"year", "month":"month", "day":"day"}))

def hhnm_to_timedelta(val):
    val = int(val)
    return pd.Timedelta(hours=val // 100, minutes=val % 100)

df["dep_datetime"] = df["date"] + df["sched_dep_time"].apply(hhnm_to_timedelta)
df["arr_datetime"] = df["dep_datetime"] + pd.to_timedelta(df["arr_time"], unit="m")

# 3. Fill missing tail numbers (plane IDs)
df["tailnum"] = np.where(df["tailnum"].isnull(), "UNK-" + df.index.astype(str), df["tailnum"])


# 4. Generate telemetry columns

n = len(df)

df["air_time"] = df["air_time"].fillna(df["air_time"].median())
air_max = df["air_time"].max()

# Battery: starts high, degrades with flight time, random anomalies
base_battery = 100 - (df["air_time"] / air_max * 45)
noise = rng.normal(0, 4, n)
battery = (base_battery + noise).clip(5, 100)

# Inject realistic battery filures (1.5% of flights)
fail_mask = rng.random(n) < 0.015
battery[fail_mask] = rng.uniform(5, 18, fail_mask.sum())
df["battery_pct"] = battery.round(1)


# Temperature: correlated with month (summer hotter) + random
month_temp_base = {1:2, 2:4, 3:9, 4:15, 5:20, 6:26, 7:30, 8:29, 9:23, 10:16, 11:9, 12:3}
base_temp = df['month'].map(month_temp_base)
temp_noise = rng.normal(0, 5, n)
df["temperature_c"] = (base_temp + temp_noise).round(1)

altitude = (
    (df["air_time"] / air_max * 2800
     + rng.normal(0, 500, n))
    .clip(1000, 42000)
    .round(0)
)

# remove invalid values BEFORE int conversion
altitude = np.nan_to_num(altitude, nan=1000, posinf=42000, neginf=1000)
df["altitude_ft"] = altitude.astype(int)


# Speed: knots, correlated with distance/air_time
df["speed_kts"] = (
    (df["distance"] / (df["air_time"].replace(0, np.nan) / 60))
    .replace([np.inf, -np.inf], np.nan)
    .fillna(0)
    .clip(80, 560)
    .round(1)
)


# GPS coordinates: Origin airport -> destination (linear interpolation midpoint)
AIRPORT_COORDS = {
    "JFK": (40.6413, -73.7781), "LGA": (40.7769, -73.8740), "EWR": (40.6895, -74.1745),
    "LAX": (33.9425, -118.4081),"ORD": (41.9742, -87.9073), "ATL": (33.6407, -84.4277),
    "DFW": (32.8998, -97.0403), "DEN": (39.8561, -104.6737),"SFO": (37.6213, -122.3790),
    "SEA": (47.4502, -122.3088),"MIA": (25.7959, -80.2870), "BOS": (42.3656, -71.0096),
    "PHX": (33.4373, -112.0078),"IAH": (29.9902, -95.3368), "LAS": (36.0840, -115.1537),
    "MCO": (28.4312, -81.3081), "CLT": (35.2140, -80.9431), "MSP": (44.8848, -93.2223),
    "DTW": (42.2124, -83.3534), "PHL": (39.8721, -75.2411), "SLC": (40.7884, -111.9778),
    "FLL": (26.0726, -80.1527), "BWI": (39.1754, -76.6682), "IAD": (38.9531, -77.4565),
    "MDW": (41.7868, -87.7522), "TPA": (27.9755, -82.5332), "SAN": (32.7338, -117.1933),
    "BNA": (36.1245, -86.6782), "HOU": (29.6454, -95.2789), "AUS": (30.1975, -97.6664),
    "PBI": (26.6832, -80.0956), "MSY": (29.9934, -90.2580), "STL": (38.7487, -90.3700),
    "RDU": (35.8801, -78.7880), "SJU": (18.4394, -66.0018), "OAK": (37.7213,-122.2208),
    "MCI": (39.2976, -94.7139), "IND": (39.7173, -86.2944), "CLE": (41.4117, -81.8498),
}

def get_coord(airport, offset_idx, coord_idx):
    coord = AIRPORT_COORDS.get(airport)
    if coord:
        return coord[coord_idx] + rng.normal(0, 0.05)
    return rng.uniform(-90+coord_idx*90, 90-coord_idx*30)

df["origin_lat"] = df["origin"].apply(lambda x: get_coord(x, 0, 0))
df["origin_lon"] = df["origin"].apply(lambda x: get_coord(x, 0, 1))
df["dest_lat"] = df["dest"].apply(lambda x: get_coord(x, 0, 0))
df["dest_lon"] = df["dest"].apply(lambda x: get_coord(x, 0, 1))

# Current GPS = midpoint + noise (simulate in-flight position)
df["gps_lat"] = ((df["origin_lat"] + df["dest_lat"]) / 2 + rng.normal(0, 0.2, n)).round(5)
df["gps_lon"] = ((df["origin_lon"] + df["dest_lon"]) / 2 + rng.normal(0, 0.2, n)).round(5)


# 5. Error codes & failure classification
ERROR_TYPES = {
    "NONE":         0.78,
    "BATT_LOW":     0.05,  
    "GPS_LOSS":     0.04,  
    "MOTOR_FAULT":  0.03, 
    "TEMP_HIGH":    0.04,  
    "COMM_LOSS":    0.03,   
    "SENSOR_ERR":   0.02,  
    "WIND_SHEAR":   0.01,  
}

error_codes = rng.choice(
    list(ERROR_TYPES.keys()),
    size = n,
    p = list(ERROR_TYPES.values())
)

# Override: force BATTERY_LOW where battery_pct is low
error_codes[df["battery_pct"].values < 20] = "BATT_LOW"
# fORCE TEMP_HIGH where temperature spikes
error_codes[df["temperature_c"].values > 38] = "TEMP_HIGH"
df["error_code"] = error_codes


# 6. Flight outcome
# A flight "fails" if it is has a severe error OR massive arrival delay

df["flight_status"] = "SUCCESS"
fail_condition = (
    (df["error_code"].isin(["BATT_LOW", "GPS_LOSS", "MOTOR_FAULT", "COMM_LOSS"])) | 
    (df["arr_delay"] > 120) | (df["dep_delay"] > 180)
)

df.loc[fail_condition, "flight_status"] = "FAILURE"

# CANCELED where dep_time was NaN (already dropped - keep canceled as subset)
df["cancelled"] = 0

# 7. Severity score (0-100, higher = more critical)
sev = np.zeros(n)
sev += np.where(df["error_code"] != "NONE", 30, 0)
sev += np.where(df["battery_pct"] < 20, 25, 0)
sev += np.where(df["battery_pct"] < 10, 20, 0)      
sev += np.where(df["arr_delay"] > 60, 15, 0)
sev += np.where(df["arr_delay"] > 120, 10, 0)
sev += np.where(df["temperature_c"] > 35, 10, 0)
sev += rng.uniform(0, 5, n)
df["severity_score"] = sev.clip(0, 100).round(1)

# 8. Select and prepare final columns
df["dep_datetime_ts"] = df["dep_datetime"]
df["arr_datetime_ts"] = df["arr_datetime"]

df_out = df[[
    "id","tailnum","carrier","name","flight",
    "dep_datetime_ts","arr_datetime_ts","air_time","distance",
    "origin","dest","origin_lat","origin_lon","dest_lat","dest_lon",
    "gps_lat","gps_lon","altitude_ft","speed_kts",
    "battery_pct","temperature_c",
    "dep_delay","arr_delay",
    "error_code","flight_status","severity_score","cancelled"
]].copy()
 
print(f"  Final dataset shape: {df_out.shape}")
print(f"  Failure rate: {(df_out.flight_status=='FAILURE').mean():.1%}")
print(f"  Error distribution:\n{df_out.error_code.value_counts()}")


# 9. Save CSVs
csv_path = OUT_DIR / "flights.csv"
df_out.to_csv(csv_path, index=False)

print(f"\n  Saved → {csv_path}")
print("\n Done! Run ingest.py next.")