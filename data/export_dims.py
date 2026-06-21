import sqlite3
import pandas as pd
from pathlib import Path

BASE = Path(__file__).parent.parent
DB = BASE / "data" / "processed" / "flights.db"
OUT = BASE / "data" / "processed"

conn = sqlite3.connect(DB)

tables = ["dim_carriers", "dim_airports", "monthly_summary"]

for t in tables:
    df = pd.read_sql_query(f"SELECT * FROM {t}", conn)
    out_path = OUT / f"{t}.csv"
    df.to_csv(out_path, index=False)
    print(f"Exported {t} -> {out_path} ({len(df)} rows)")

conn.close()