# Layer 4 — Real-Time Flight Simulator
import pandas as pd
import numpy as np
import time, json, argparse, csv, sys
from pathlib import Path
from datetime import datetime
from loguru import logger
 
BASE  = Path(__file__).parent.parent
CLEAN = BASE / "data" / "processed" / "flights_clean.csv"
LOG   = BASE / "streaming" / "live_events.csv"

 
# Alert rules
ALERT_RULES = [
    {"name": "MISSION_ABORT",    "col": "is_cancelled",    "op": "eq",  "threshold": 1,    "severity": "CRITICAL"},
    {"name": "CRITICAL_DELAY",   "col": "dep_delay",       "op": "gt",  "threshold": 180,  "severity": "CRITICAL"},
    {"name": "SEVERE_DELAY",     "col": "dep_delay",       "op": "gt",  "threshold": 60,   "severity": "HIGH"},
    {"name": "ARRIVAL_DELAY",    "col": "arr_delay",       "op": "gt",  "threshold": 120,  "severity": "HIGH"},
    {"name": "LOW_SPEED",        "col": "speed_mph",       "op": "lt",  "threshold": 250,  "severity": "MEDIUM"},
    {"name": "INEFFICIENCY",     "col": "efficiency_score","op": "lt",  "threshold": -30,  "severity": "MEDIUM"},
]

def check_alerts(row: dict) -> list:
    triggered = []
    for rule in ALERT_RULES:
        val = row.get(rule["col"])
        if val is None or (isinstance(val, float) and np.isnan(val)):
            continue
        hit = False
        if rule["op"] == "gt"  and val >  rule["threshold"]: hit = True
        if rule["op"] == "lt"  and val <  rule["threshold"]: hit = True
        if rule["op"] == "eq"  and val == rule["threshold"]: hit = True
        
        if hit: 
            triggered.append({
                "alert": rule["name"],
                "severity": rule["severity"],
                "threshold": rule["threshold"],
                "actual": round(float(val), 2)
            })
    return triggered
    
def format_event(row: dict, alerts: list) -> str:
    ts = datetime.utcnow().strftime("%H:%M:%S")
    badge = "🔴" if any(a["severity"]=="CRITICAL" for a in alerts) else \
            "🟠" if any(a["severity"]=="HIGH"     for a in alerts) else \
            "🟡" if alerts else "🟢"
            
    line  = (f"[{ts}] {badge}  Flight {row.get('id','?'):>6} | "
             f"{row.get('origin','?')}->{row.get('dest','?'):4s} | "
             f"Carrier: {row.get('carrier','?'):2s} | "
             f"Drone: {str(row.get('tailnum','?')):8s} | "
             f"Delay: {row.get('dep_delay', 0):+6.0f}m | "
             f"Speed: {row.get('speed_mph', 0):5.0f}mph")
    
    if alerts:
        for a in alerts:
            line += f"\n⚠ ALERT [{a['severity']}] {a['alert']} "
            line += f"(val={a['actual']}, threshold={a['threshold']})"
    return line

def run(speed: float=0.3, max_events: int=500, output: str="console"):
    logger.info(f"starting simulator | speed={speed}s/event | max={max_events}")
    
    df = pd.read_csv(CLEAN).sample(frac=1, random_state=42).head(max_events)
    
    csv_file = None
    writer = None
    stats = {"total": 0, "alerts": 0, "critical": 0}
    
    if output == "csv":
        csv_file = open(LOG, "w", newline="")
        writer = csv.writer(csv_file)
        writer.writerow(["timestamp", "id", "carrier", "origin", 
                         "dest", "tailnum", "dep_delay", "speed_mph",
                         "alert", "severity"])
        logger.info(f"Logging events to {LOG}")

    print("\n" + "="*80)
    print("FLEET HEALTH MONITORING - Live Event Stream")
    print("Press Ctrl+C to stop")
    print("="*80 + "\n")

    try:
        for _, row in df.iterrows():
            row_d  = row.to_dict()
            alerts = check_alerts(row_d)
            stats["total"]    += 1
            stats["alerts"]   += 1 if alerts else 0
            stats["critical"] += sum(1 for a in alerts if a["severity"] == "CRITICAL")

            print(format_event(row_d, alerts))

            if writer and alerts:        
                ts = datetime.utcnow().isoformat()
                for a in alerts:
                    writer.writerow([
                        ts, row_d.get("id"), row_d.get("carrier"),
                        row_d.get("origin"), row_d.get("dest"),
                        row_d.get("tailnum"), row_d.get("dep_delay"),
                        row_d.get("speed_mph"), a["alert"], a["severity"]
                    ])

            if stats["total"] % 50 == 0:
                alert_rate = stats["alerts"] / stats["total"] * 100
                print(f"\nStats @ event {stats['total']}  "
                      f"Alert rate: {alert_rate:.1f}%  |  "
                      f"Critical: {stats['critical']}\n")

            time.sleep(speed)

    except KeyboardInterrupt:
        print("\n\nSimulation stopped by user.")

    finally:
        if csv_file:
            csv_file.close()

    print(f"\n{'═'*60}")
    print(f"  Simulation complete")
    print(f"  Events processed : {stats['total']}")
    print(f"  Alerts triggered : {stats['alerts']} ({stats['alerts']/max(1,stats['total'])*100:.1f}%)")
    print(f"  Critical alerts  : {stats['critical']}")
    print(f"{'═'*60}")
 
 
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--speed",  type=float, default=0.2,     help="Seconds between events")
    ap.add_argument("--events", type=int,   default=200,     help="Max events to stream")
    ap.add_argument("--output", choices=["console","csv"],   default="console")
    args = ap.parse_args()
    run(speed=args.speed, max_events=args.events, output=args.output)