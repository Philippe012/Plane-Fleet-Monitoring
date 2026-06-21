""" LAYER 4b -- ALERT SYSTEM (Batch Mode)
    Scans full dataset for alert conditions and:
    - prints summary report
    - Exports streaming/alerts_report.csv(for Power BI)
    - Exports powerbi_exports/21_alerts.csv
    
"""

import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime
from loguru import logger
 
BASE  = Path(__file__).parent.parent
CLEAN = BASE / "data" / "processed" / "flights_clean.csv"
OUT = BASE / "streaming" / "alerts_report.csv"
PBI = BASE / "powerbi_exports" / "21_alerts.csv"

RULES = [
    ("MISSION_ABORT",   "is_cancelled",     "eq",  1,    "CRITICAL"),
    ("CRITICAL_DELAY",  "dep_delay",        "gt",  180,  "CRITICAL"),
    ("SEVERE_DELAY",    "dep_delay",        "gt",  60,   "HIGH"),
    ("ARRIVAL_DELAY",   "arr_delay",        "gt",  120,  "HIGH"),
    ("LOW_SPEED",       "speed_mph",        "lt",  250,  "MEDIUM"),
    ("INEFFICIENCY",    "efficiency_score", "lt",  -30,  "MEDIUM"),
]
 
logger.info("Loading …")
df = pd.read_csv(CLEAN)

rows = []
for name, col, op, threshold, sev in RULES:
    if col not in df.columns: continue
    s = df[col].fillna(np.nan)
    if   op == "gt": mask = s > threshold
    elif op == "lt": mask = s < threshold
    elif op == "eq": mask = s == threshold
    subset = df[mask].copy()
    subset["alert_name"]  = name
    subset["alert_sev"]   = sev
    subset["threshold"]   = threshold
    subset["alert_value"] = subset[col].round(2)
    rows.append(subset)
    logger.info(f"  {name:22s} [{sev:8s}]  →  {len(subset):,} flights")

alerts = pd.concat(rows, ignore_index=True)
logger.success(f"Total alert events: {len(alerts):,}")

keep = ["id","carrier","name","tailnum","origin","dest","route",
        "month","month_name","hour","time_of_day","season",
        "dep_delay","arr_delay","speed_mph","efficiency_score","error_severity",
        "is_cancelled","is_failure",
        "alert_name","alert_sev","threshold","alert_value",
        "origin_lat","origin_lon","dest_lat","dest_lon"]

keep = [c for c in keep if c in alerts.columns]
alerts[keep].to_csv(OUT, index=False)
alerts[keep].to_csv(PBI, index=False)

# Summary Report
print(f"""
{'='*65}
  DRONE FLEET ALERT SYSTEM — Batch Report
  Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}
{'='*65}
 
  Total alert events : {len(alerts):,}
  Unique flights     : {alerts['id'].nunique():,}
  Unique drones      : {alerts['tailnum'].nunique():,}
 
── By Severity ──""")
for sev, grp in alerts.groupby("alert_sev"):
    print(f"  {sev:10s}: {len(grp):,} events")
 
print("\n── By Alert Type ──")
for name, grp in alerts.groupby("alert_name"):
    top_carrier = grp["carrier"].value_counts().idxmax()
    print(f"  {name:22s}: {len(grp):,} events  (top carrier: {top_carrier})")
 
print("\n── Carriers Most Affected ──")
carrier_alerts = alerts.groupby(["carrier","name"])["id"].count().sort_values(ascending=False)
for (c, cn), count in carrier_alerts.head(5).items():
    print(f"  {c} ({cn[:25]:25s}): {count:,} alerts")
 
print(f"""
  Outputs saved:
    streaming/alerts_report.csv
    powerbi_exports/21_alerts.csv
{'='*65}
""")