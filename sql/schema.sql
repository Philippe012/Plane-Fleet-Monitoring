-- =============================================================================
-- schema.sql
-- plane Fleet Health Monitoring System
-- Compatible: SQLite · PostgreSQL · Snowflake
-- =============================================================================

-- Drop existing tables (safe re-run)
DROP TABLE IF EXISTS flights;
DROP TABLE IF EXISTS planes;
DROP TABLE IF EXISTS error_summary;
DROP TABLE IF EXISTS monthly_kpis;

-- -----------------------------------------------------------------------------
-- FLIGHTS — one row per flight leg
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS flights (
    id                    INTEGER       PRIMARY KEY,
    tailnum               TEXT          NOT NULL,
    fleet_name            TEXT          NOT NULL,
    carrier_code          TEXT          NOT NULL,
    flight_number         INTEGER,
    departure_ts          TIMESTAMP,
    arrival_ts            TIMESTAMP,
    flight_duration_min   REAL,
    distance_miles        REAL,
    origin_airport        TEXT,
    dest_airport          TEXT,
    origin_lat            REAL,
    origin_lon            REAL,
    dest_lat              REAL,
    dest_lon              REAL,
    gps_lat               REAL,
    gps_lon               REAL,
    altitude_ft           INTEGER,
    speed_kts             REAL,
    battery_pct           REAL,
    temperature_c         REAL,
    dep_delay_min         REAL,
    arr_delay_min         REAL,
    error_code            TEXT          DEFAULT 'NONE',
    flight_status         TEXT          DEFAULT 'SUCCESS',
    severity_score        REAL          DEFAULT 0,
    cancelled             INTEGER       DEFAULT 0
);

-- -----------------------------------------------------------------------------
-- planeS — one row per plane unit
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS planes (
    tailnum               TEXT          PRIMARY KEY,
    fleet_name            TEXT,
    carrier_code          TEXT,
    total_flights         INTEGER,
    total_failures        INTEGER,
    avg_battery           REAL,
    avg_severity          REAL,
    failure_rate_pct      REAL,
    first_flight          TIMESTAMP,
    last_flight           TIMESTAMP
);

-- -----------------------------------------------------------------------------
-- ERROR_SUMMARY — aggregated error metrics
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS error_summary (
    error_code            TEXT,
    flight_status         TEXT,
    count                 INTEGER,
    avg_severity          REAL,
    PRIMARY KEY (error_code, flight_status)
);

-- -----------------------------------------------------------------------------
-- MONTHLY_KPIS — pre-aggregated KPI table for dashboard / Power BI
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS monthly_kpis (
    month                 TEXT          PRIMARY KEY,
    total_flights         INTEGER,
    failures              INTEGER,
    avg_dep_delay         REAL,
    avg_arr_delay         REAL,
    avg_battery           REAL,
    avg_severity          REAL,
    success_rate_pct      REAL
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_flights_plane   ON flights(tailnum);
CREATE INDEX IF NOT EXISTS idx_flights_status  ON flights(flight_status);
CREATE INDEX IF NOT EXISTS idx_flights_error   ON flights(error_code);
CREATE INDEX IF NOT EXISTS idx_flights_dep_ts  ON flights(departure_ts);
CREATE INDEX IF NOT EXISTS idx_flights_carrier ON flights(carrier_code);
CREATE INDEX IF NOT EXISTS idx_flights_origin  ON flights(origin_airport);