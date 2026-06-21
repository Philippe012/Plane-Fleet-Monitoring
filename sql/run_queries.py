"""
SQL Layer Executor
===================
Runs all queries from sql/flight_metrics.sql against flights.db
Exports each result set to powerbi_exports/ as numbered CSVs.

Input:  data/processed/flights.db
        sql/flight_metrics.sql
Output: powerbi_exports/01_*.csv through 10_*.csv
"""

import sqlite3
import pandas as pd
import numpy as np
from pathlib import Path
from loguru import logger

BASE = Path(__file__).parent.parent
DB = BASE / "data" / "processed" / "flights.db"
SQL_FILE = BASE / "sql" / "flight_metrics.sql"
PBI = BASE / "powerbi_exports"
PBI.mkdir(parents=True, exist_ok=True)

logger.info(f"Connecting to {DB}...")
if not DB.exists():
    raise FileNotFoundError(f"Database not found: {DB}\nRun data/ingest.py first.")

conn = sqlite3.connect(DB)
cols = pd.read_sql_query("PRAGMA table_info(flights)", conn)
print(cols[["name", "type"]])
# Read and split SQL file into individual queries
logger.info(f"Loading queries from {SQL_FILE}...")
sql_content = SQL_FILE.read_text(encoding="utf-8")

# Split by query comments: "-- ── Q1: ..."
import re
pattern = re.compile(
    r'--\s*─{2,}\s*Q\d+:\s*([^\n]+)\n(.*?)(?=--\s*─{2,}\s*Q\d+:|\Z)',
    re.DOTALL
)
matches = pattern.findall(sql_content)

query_titles = [title.strip() for title, _ in matches]
queries = [query.strip() for _, query in matches]


logger.info(f"Found {len(queries)} queries: {[t.strip() for t in query_titles]}")

# Output filename mapping
output_files = [
    "01_fleet_kpis.csv",
    "02_carrier_scorecard.csv",
    "03_drone_mtbf.csv",
    "04_failure_causes.csv",
    "05_monthly_trends.csv",
    "06_worst_routes.csv",
    "07_hourly_heatmap.csv",
    "08_seasonal_perf.csv",
    "09_drone_quartiles.csv",
    "10_incident_rates.csv",
]

results = {}
for idx, (query, title, outfile) in enumerate(zip(queries, query_titles, output_files), 1):
    try:
        logger.info(f"[{idx}/10] Running: {title.strip()}")
        df_result = pd.read_sql_query(query, conn)
        
        if df_result.empty:
            logger.warning(f"  ⚠ Query returned 0 rows")
        else:
            # Round numeric columns for cleaner Power BI import
            numeric_cols = df_result.select_dtypes(include=[np.number]).columns
            for col in numeric_cols:
                if df_result[col].notna().any():
                    # Round to 2 decimals if small values, 1 if large
                    if df_result[col].abs().max() < 100:
                        df_result[col] = df_result[col].round(2)
                    else:
                        df_result[col] = df_result[col].round(1)
            
            output_path = PBI / outfile
            df_result.to_csv(output_path, index=False)
            logger.success(f"  → {output_path} ({len(df_result):,} rows, {len(df_result.columns)} cols)")
            results[title.strip()] = len(df_result)
            
    except Exception as e:
        logger.error(f"  Query {idx} failed: {e}")
        # Save error info for debugging
        error_file = PBI / f"ERROR_Q{idx}_{outfile}"
        error_file.write_text(f"Query:\n{query}\n\nError:\n{str(e)}", encoding="utf-8")

conn.close()

# ── SUMMARY REPORT ────────────────────────────────────────────────────
print(f"""
{'='*70}
SQL Query Execution Complete
{'='*70}

Results exported to powerbi_exports/:
""")

for title, count in results.items():
    print(f"  • {title:35s} → {count:6,} rows")

missing = len(output_files) - len(results)
if missing > 0:
    print(f"\n⚠ {missing} query(s) failed — check logs above")

print(f"""
📊 Ready for Power BI:
  1. Open Power BI Desktop
  2. Get Data → Text/CSV → Select powerbi_exports/ folder
  3. Transform Data → Ensure date columns are set to Date type
  4. Build visuals using the pre-computed KPIs

🔑 Pro Tips:
  • Use 01_fleet_kpis.csv for executive KPI cards
  • Join 02_carrier_scorecard.csv with dim_carriers for rich tooltips
  • 06_worst_routes.csv + 20_route_geo.csv = powerful map visual
  • 10_incident_rates.csv is your leading indicator for ops reviews

{'='*70}
""")