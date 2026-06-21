-- ── Q1: FLEET HEADLINE KPIs
SELECT
    COUNT(*)                                              AS total_missions,
    ROUND(AVG(mission_success) * 100, 2)                  AS mission_success_rate_pct,
    ROUND(AVG(is_on_time)      * 100, 2)                  AS on_time_rate_pct,
    ROUND(AVG(is_cancelled)    * 100, 2)                  AS abort_rate_pct,
    ROUND(AVG(is_failure)      * 100, 2)                  AS failure_rate_pct,
    ROUND(AVG(dep_delay),  1)                             AS avg_departure_delay_min,
    ROUND(AVG(arr_delay),  1)                             AS avg_arrival_delay_min,
    ROUND(AVG(air_time),   1)                             AS avg_mission_duration_min,
    ROUND(AVG(speed_mph),  1)                             AS avg_speed_mph,
    COUNT(DISTINCT carrier)                               AS active_carriers,
    COUNT(DISTINCT tailnum)                              AS active_planes,
    COUNT(DISTINCT route)                                 AS total_routes
FROM flights;



-- ── Q2: CARRIER RELIABILITY SCORECARD (with RANK window functions) ──
WITH carrier_stats AS (
    SELECT
        f.carrier,
        dc.name,
        COUNT(*)                                           AS total_missions,
        ROUND(AVG(f.is_on_time)       * 100, 2)            AS on_time_pct,
        ROUND(AVG(f.is_cancelled)     * 100, 2)            AS abort_pct,
        ROUND(AVG(f.is_failure)       * 100, 2)            AS failure_pct,
        ROUND(AVG(f.dep_delay),       1)                   AS avg_dep_delay,
        ROUND(AVG(f.arr_delay),       1)                   AS avg_arr_delay,
        ROUND(AVG(f.speed_mph),       1)                   AS avg_speed,
        ROUND(AVG(f.efficiency_score),2)                   AS avg_efficiency,
        COUNT(DISTINCT f.tailnum)                         AS fleet_size,
        COUNT(DISTINCT f.route)                            AS routes_served,
        -- Incident rate per 1,000 missions
        ROUND(SUM(CASE WHEN f.is_cancelled=1 OR f.dep_delay>120 THEN 1 ELSE 0 END)
              * 1000.0 / COUNT(*), 2)                      AS incidents_per_1000
    FROM flights f
    JOIN dim_carriers dc ON f.carrier = dc.carrier
    GROUP BY f.carrier, dc.name
)
SELECT
    *,
    RANK() OVER (ORDER BY on_time_pct     DESC)  AS reliability_rank,
    RANK() OVER (ORDER BY failure_pct     ASC)   AS safety_rank,
    RANK() OVER (ORDER BY avg_dep_delay   ASC)   AS punctuality_rank,
    RANK() OVER (ORDER BY incidents_per_1000 ASC) AS incident_rank
FROM carrier_stats
ORDER BY reliability_rank;


-- ── Q3: MEAN TIME BETWEEN FAILURES (MTBF) PER plane ──────────────
-- Failure = cancelled OR dep_delay > 60 min
WITH plane_seq AS (
    SELECT
        tailnum,
        id,
        dep_datetime_ts,
        is_failure,
        ROW_NUMBER() OVER (PARTITION BY tailnum ORDER BY dep_datetime_ts) AS seq
    FROM flights
    WHERE tailnum IS NOT NULL
),
gaps AS (
    SELECT
        tailnum,
        seq,
        is_failure,
        seq - COALESCE(
            MAX(CASE WHEN is_failure = 1 THEN seq END)
                OVER (PARTITION BY tailnum ORDER BY seq
                      ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),
            0
        ) AS missions_since_last_failure
    FROM plane_seq
),
mtbf AS (
    SELECT
        tailnum,
        COUNT(*)                                                         AS total_missions,
        SUM(is_failure)                                                  AS total_failures,
        ROUND(AVG(CASE WHEN is_failure=0 THEN missions_since_last_failure END), 1) AS mtbf,
        ROUND(SUM(is_failure) * 100.0 / COUNT(*), 2)                    AS failure_rate_pct
    FROM gaps
    GROUP BY tailnum
    HAVING total_missions >= 10
)
SELECT * FROM mtbf
ORDER BY failure_rate_pct DESC
LIMIT 50;


-- ── Q4: FAILURE CAUSE BREAKDOWN 
SELECT
    error_severity,
    COUNT(*)                                               AS flight_count,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER (), 2)    AS pct_of_total,
    ROUND(AVG(dep_delay), 1)                               AS avg_dep_delay,
    ROUND(AVG(arr_delay), 1)                               AS avg_arr_delay,
    COUNT(DISTINCT tailnum)                               AS planes_affected,
    COUNT(DISTINCT carrier)                                AS carriers_affected
FROM flights
GROUP BY error_severity
ORDER BY
    CASE error_severity
        WHEN 'MISSION_ABORTED'  THEN 1
        WHEN 'CRITICAL_FAILURE' THEN 2
        WHEN 'SEVERE_ANOMALY'   THEN 3
        WHEN 'MODERATE_ANOMALY' THEN 4
        WHEN 'MINOR_ANOMALY'    THEN 5
        WHEN 'NOMINAL'          THEN 6
    END;


-- ── Q5: MONTHLY TREND + 3-MONTH ROLLING AVG
WITH monthly AS (
    SELECT
        month, month_name,
        COUNT(*)                             AS flights,
        ROUND(AVG(is_on_time)   * 100, 2)    AS on_time_pct,
        ROUND(AVG(is_cancelled) * 100, 2)    AS abort_pct,
        ROUND(AVG(is_failure)   * 100, 2)    AS failure_pct,
        ROUND(AVG(dep_delay),   1)           AS avg_dep_delay
    FROM flights
    GROUP BY month, month_name
)
SELECT
    month, month_name, flights,
    on_time_pct, abort_pct, failure_pct, avg_dep_delay,
    ROUND(AVG(on_time_pct)   OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS on_time_3m_avg,
    ROUND(AVG(failure_pct)   OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS failure_3m_avg,
    ROUND(AVG(avg_dep_delay) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW), 2) AS delay_3m_avg,
    SUM(flights)             OVER (ORDER BY month ROWS UNBOUNDED PRECEDING)                      AS cumulative_flights
FROM monthly ORDER BY month;


-- ── Q6: WORST 20 ROUTES BY FAILURE RATE ──────────────────────────
SELECT
    route, origin, dest,
    COUNT(*)                                 AS missions,
    ROUND(AVG(is_failure)   * 100, 2)        AS failure_pct,
    ROUND(AVG(is_cancelled) * 100, 2)        AS abort_pct,
    ROUND(AVG(arr_delay),   1)               AS avg_arr_delay,
    ROUND(AVG(distance),    0)               AS avg_distance_miles,
    ROUND(AVG(speed_mph),   1)               AS avg_speed,
    COUNT(DISTINCT tailnum)                 AS planes_used
FROM flights
GROUP BY route, origin, dest
HAVING missions >= 50
ORDER BY failure_pct DESC
LIMIT 20;


-- ── Q7: HOUR-OF-DAY OPERATIONAL HEATMAP ──────────────────────────
SELECT
    hour, time_of_day,
    COUNT(*)                                  AS flights,
    ROUND(AVG(dep_delay),        1)           AS avg_dep_delay,
    ROUND(AVG(is_on_time) * 100, 2)           AS on_time_pct,
    ROUND(AVG(is_failure) * 100, 2)           AS failure_pct,
    ROUND(AVG(is_cancelled)*100, 2)           AS abort_pct
FROM flights
GROUP BY hour, time_of_day
ORDER BY hour;


-- ── Q8: SEASONAL PERFORMANCE ──────────────────────────────────────
SELECT
    season,
    COUNT(*)                                  AS missions,
    ROUND(AVG(dep_delay),        1)           AS avg_dep_delay,
    ROUND(AVG(arr_delay),        1)           AS avg_arr_delay,
    ROUND(AVG(is_on_time) * 100, 2)           AS on_time_pct,
    ROUND(AVG(is_failure) * 100, 2)           AS failure_pct,
    ROUND(AVG(is_cancelled)*100, 2)           AS abort_pct,
    ROUND(AVG(speed_mph),        1)           AS avg_speed_mph
FROM flights
GROUP BY season
ORDER BY CASE season WHEN 'SPRING' THEN 1 WHEN 'SUMMER' THEN 2
                     WHEN 'FALL'   THEN 3 WHEN 'WINTER'  THEN 4 END;


-- ── Q9: plane EFFICIENCY QUARTILES (NTILE window) ────────────────
WITH plane_perf AS (
    SELECT
        tailnum, carrier,
        COUNT(*)                              AS missions,
        ROUND(AVG(speed_mph),       1)        AS avg_speed,
        ROUND(AVG(efficiency_score),2)        AS avg_efficiency,
        ROUND(AVG(arr_delay),       1)        AS avg_arr_delay,
        ROUND(AVG(is_on_time)*100,  2)        AS on_time_pct,
        ROUND(AVG(is_failure)*100,  2)        AS failure_pct
    FROM flights
    WHERE tailnum IS NOT NULL
    GROUP BY tailnum, carrier
    HAVING missions >= 20
)
SELECT *,
    NTILE(4) OVER (ORDER BY avg_efficiency DESC) AS efficiency_quartile,
    NTILE(4) OVER (ORDER BY failure_pct    ASC)  AS safety_quartile
FROM plane_perf
ORDER BY avg_efficiency DESC
LIMIT 60;


-- ── Q10: INCIDENT RATE PER 1,000 MISSIONS (executive KPI) ────────
SELECT
    f.carrier,
    dc.name,
    COUNT(*)                                                             AS total_missions,
    SUM(CASE WHEN f.is_cancelled=1 OR f.dep_delay>120 THEN 1 ELSE 0 END) AS incidents,
    ROUND(SUM(CASE WHEN f.is_cancelled=1 OR f.dep_delay>120 THEN 1 ELSE 0 END)
          * 1000.0 / COUNT(*), 2)                                        AS incidents_per_1000,
    ROUND(AVG(f.is_on_time) * 100, 2)                                    AS on_time_pct
FROM flights f
JOIN dim_carriers dc ON f.carrier = dc.carrier
GROUP BY f.carrier, dc.name
ORDER BY incidents_per_1000 DESC;