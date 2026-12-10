-- Nearest-rank percentiles for local Python ranking calls; skips unmeasured rows.
WITH samples AS (
    SELECT ranker, latency_ms,
           ROW_NUMBER() OVER (PARTITION BY ranker ORDER BY latency_ms) AS ordinal,
           COUNT(*) OVER (PARTITION BY ranker) AS samples
    FROM portfolio_predictions
    WHERE batch_id = :batch_id AND latency_ms IS NOT NULL
)
SELECT ranker, MAX(samples) AS samples,
       MAX(CASE WHEN ordinal * 100 >= samples * 50 AND (ordinal - 1) * 100 < samples * 50
                THEN latency_ms END) AS p50_ms,
       MAX(CASE WHEN ordinal * 100 >= samples * 95 AND (ordinal - 1) * 100 < samples * 95
                THEN latency_ms END) AS p95_ms
FROM samples GROUP BY ranker ORDER BY ranker;
