# ✈️ Drone Fleet Health Monitoring System
**Real airline data · SQL · Python · Power BI · GIS · Anomaly Detection · Streaming**

> Simulates how a company like **Zipline** monitors fleet performance and safety — using 336,776 real 2013 NYC flight records as mission data.

---

## 🗂️ Project Structure

```
drone-fleet-monitoring/
│
├── data/
│   ├── raw/
│   │   └── flights.csv              ← 336K real flights (source data)
│   └── processed/
│       ├── flights_clean.csv        ← enriched, 42 columns
│       ├── flights.db               ← SQLite (Snowflake-equivalent)
│       └── anomalies.csv            ← ML-detected anomalies
│
├── sql/
│   ├── schema.sql                   ← All table definitions + indexes
│   ├── flight_metrics.sql           ← 10 advanced KPI queries
│   └── run_queries.py               ← Run all SQL → export CSVs
│
├── analysis/
│   ├── anomaly_detection.py         ← Z-Score + IQR + Isolation Forest
│   ├── time_series.py               ← Temporal trend analysis
│   ├── correlation.py               ← Statistical correlations
│   └── gis_analysis.py              ← Folium maps + route heatmaps
│
├── streaming/
│   ├── simulator.py                 ← Real-time event stream
│   ├── alert_system.py              ← Batch alert scanner
│   └── alerts_report.csv            ← Alert log output
│
├── dashboard/
│   └── maps/
│       ├── failure_heatmap.html     ← Interactive heatmap
│       └── flight_paths.html        ← Colour-coded route map
│
├── powerbi_exports/                 ← 21 CSVs ready to import
├── tests/
│   ├── test_data_quality.py         ← 11 data quality tests
│   └── test_anomalies.py            ← 6 anomaly detection tests
│
└── docs/
    ├── data_dictionary.md
    └── powerbi_guide.md
```

---

## 🚀 How to Run (complete order)

```bash
# 1. Setup
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 2. Ingest + clean data → builds SQLite DB
python3 data/ingest.py

# 3. Export all SQL analytics → powerbi_exports/
python3 sql/run_queries.py

# 4. Anomaly detection (Z-Score + IQR + Isolation Forest)
python3 analysis/anomaly_detection.py

# 5. Time-series analysis
python3 analysis/time_series.py

# 6. Correlation analysis
python3 analysis/correlation.py

# 7. GIS maps (opens as HTML in browser)
python3 analysis/gis_analysis.py

# 8. Alert system (batch)
python3 streaming/alert_system.py

# 9. Live streaming simulator
python3 streaming/simulator.py --events 100 --speed 0.3

# 10. Tests (17 tests, all pass)
python3 -m pytest tests/ -v
```

---

## 📊 Key Findings (from real data)

| Metric | Value |
|---|---|
| Total flights | 336,776 |
| Mission success rate | 97.4% |
| On-time rate (≤15 min) | 74.1% |
| Failure rate (delay>60 OR cancel) | 10.4% |
| Worst carrier (incidents/1000) | ExpressJet (EV) |
| Highest failure season | **Summer** |
| Hour → delay correlation | r = **0.905** (very strong) |
| Confirmed anomalies (ML) | 14,804 flights (4.5%) |

---

## 🛠️ Tech Stack

| Layer | Tools |
|---|---|
| Data ingestion | Python · pandas · SQLite |
| SQL analytics | 10 advanced queries · JOINs · CTEs · Window Functions |
| Anomaly detection | scikit-learn Isolation Forest · Z-Score · IQR |
| Time-series | pandas rolling avg · WoW delta · MoM change |
| GIS / maps | folium · HeatMap · PolyLine route colouring |
| Correlation | scipy Pearson r · correlation matrix |
| Streaming | Python generator · real-time alert engine |
| Dashboard | Power BI (21 CSV exports) |
| Testing | pytest · 17 tests |

---

## 📈 Power BI Dashboard Pages

1. **Executive Overview** — KPI cards · monthly trend · failure donut
2. **Fleet Deep Dive** — hour/day heatmap · drone MTBF · carrier monthly
3. **Route & GIS** — map visual · worst routes · seasonal comparison
4. **Anomaly Dashboard** — ML anomaly table · distribution · daily count

See `docs/powerbi_guide.md` for full setup instructions.

---

## 🔑 SQL Highlights

- **MTBF per drone** — window function: `MAX(failure_seq) OVER (PARTITION BY drone_id ORDER BY seq ROWS UNBOUNDED PRECEDING)`
- **3-month rolling average** — `AVG(on_time_pct) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW)`
- **Carrier ranking** — `RANK() OVER (ORDER BY on_time_pct DESC)`
- **Incident rate** — `failures * 1000.0 / total_flights`
- **Quartile bucketing** — `NTILE(4) OVER (ORDER BY efficiency DESC)`