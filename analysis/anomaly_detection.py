""" lAYER 2a Anomaly Detection
Detects abnormal flights using three methods:
    1. Z-SCORE  -> Statistical outliers on delay
    2. IQR Fence - Robust outlier detection
    3. Isolation Forest - ML-Based multivariate anomaly detection

Input:  data/processed/flights_clean.csv
Output: data/processed/anomalies.csv
        powerbi_exports/11_anomalies.csv
"""
import pandas as pd
import numpy as np
from pathlib import Path
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler
from loguru import logger


BASE = Path(__file__).parent.parent
CLEAN = BASE / "data" / "processed" / "flights_clean.csv"
OUT_CSV = BASE / "data" / "processed" / "anomalies.csv"
PBI = BASE / "powerbi_exports" / "11_anomalies.csv"

logger.info("Loading cleaned flights... ")
df = pd.read_csv(CLEAN)
logger.info(f"Loaded {len(df):,} rows")

# Features for anomaly detection
FEATURES = ["dep_delay", "arr_delay", "air_time", "distance", "speed_mph", "efficiency_score"]


# Works on non-cancelled flights that have all features
mask = (
    df["is_cancelled"] == 0
) & df[FEATURES].notna().all(axis=1)

work = df[mask].copy()
logger.info(f"Working set (non-cancelled, complete): {len(work):,} rows")

# 1. Z-SCORE
logger.info("Method 1: Z-SCORE ...")
for col in ["dep_delay", "arr_delay", "speed_mph"]:
    work[f"zscore_{col}"] = (
        (work[col] - work[col].mean()) / work[col].std()
    ).round(3)

# Move this OUTSIDE the loop
work["z_anomaly"] = (
    (work["zscore_dep_delay"].abs() > 3) |
    (work["zscore_arr_delay"].abs() > 3) |
    (work["zscore_speed_mph"].abs() > 3) 
).astype(int)
    

# 2. IQR Fence
logger.info("Method 2: IQR Fence …")
def iqr_flag(series):
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    iqr = q3 - q1
    return ((series < q1 - 3*iqr) | (series > q3 + 3*iqr)).astype(int)
 
work["iqr_anomaly"] = (
    iqr_flag(work["dep_delay"]) |
    iqr_flag(work["arr_delay"]) |
    iqr_flag(work["speed_mph"])
).astype(int)

# 3. Isolation Forest
logger.info("Method 3: Isolation Forest...")
scaler = StandardScaler()
X = scaler.fit_transform(work[FEATURES].fillna(0))
 
iso = IsolationForest(
    n_estimators=200,
    contamination=0.05, 
    random_state=42,
    n_jobs=-1
)
work["if_score"]   = iso.fit_predict(X)           # -1 = anomaly, 1 = normal
work["if_anomaly"] = (work["if_score"] == -1).astype(int)
work["if_raw_score"] = iso.decision_function(X).round(4)


# Consensus score
work["anomaly_votes"]    = work["z_anomaly"] + work["iqr_anomaly"] + work["if_anomaly"]
work["is_anomaly"]       = (work["anomaly_votes"] >= 2).astype(int)   
work["anomaly_severity"] = pd.cut(
    work["anomaly_votes"],
    bins=[-1, 0, 1, 2, 3],
    labels=["NORMAL", "WEAK_SIGNAL", "PROBABLE", "CONFIRMED"]
)

# Anomaly type labelling
def label_anomaly(row):
    labels = []
    if row.get("dep_delay", 0) > 120:      labels.append("EXTREME_DEPARTURE_DELAY")
    if row.get("arr_delay", 0) > 120:      labels.append("EXTREME_ARRIVAL_DELAY")
    if row.get("speed_mph", 500) < 200:    labels.append("LOW_SPEED")
    if row.get("speed_mph", 0) > 700:      labels.append("HIGH_SPEED")
    if row.get("efficiency_score", 0) < -50: labels.append("INEFFICIENT_ROUTE")
    return "|".join(labels) if labels else "MULTIVARIATE"

needed_cols = ["dep_delay", "arr_delay", "speed_mph", "efficiency_score", "is_anomaly"]
 
work["anomaly_type"] = work[needed_cols].apply(
    lambda r: label_anomaly(r) if r["is_anomaly"] == 1 else "", axis=1
)

# Summary
total   = len(work)
n_anom  = work["is_anomaly"].sum()
logger.success(
    f"Anomalies detected: {n_anom:,} / {total:,}  ({n_anom/total*100:.1f}%)"
)
 
print("\n── Anomaly breakdown by method ──")
print(f"  Z-Score flags    : {work['z_anomaly'].sum():,}")
print(f"  IQR flags        : {work['iqr_anomaly'].sum():,}")
print(f"  Isolation Forest : {work['if_anomaly'].sum():,}")
print(f"  Consensus (2-of-3): {n_anom:,}")
 
print("\n── Anomaly severity ──")
print(work["anomaly_severity"].value_counts().to_string())
 
print("\n── Top anomaly types ──")
types = work[work["is_anomaly"]==1]["anomaly_type"].str.split("|").explode()
print(types.value_counts().head(10).to_string())

# Save
# Full anomaly rows
anomalies = work[work["is_anomaly"]==1].copy()
anomalies.to_csv(OUT_CSV, index=False)
logger.success(f"Anomaly rows -> {OUT_CSV}")


# Power BI exports (Lighter)
pbi_cols = [
    "id","carrier","name","tailnum","origin","dest","route",
    "month","month_name","hour","dep_delay","arr_delay","air_time","distance",
    "speed_mph","efficiency_score","error_severity",
    "z_anomaly","iqr_anomaly","if_anomaly","anomaly_votes","is_anomaly",
    "anomaly_severity","anomaly_type","if_raw_score"
]

pbi_cols_exist = [c for c in pbi_cols if c in anomalies.columns]
anomalies[pbi_cols_exist].to_csv(PBI, index=False)
logger.success(f"Power BI exports -> {PBI}")