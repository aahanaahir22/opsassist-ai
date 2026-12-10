-- Incident volume counts affected cases once. Source time is used for freshness only.
SELECT SUBSTR(i.cutoff_utc, 1, 10) AS utc_day, i.expected_service AS causal_service,
       COUNT(*) AS incidents
FROM portfolio_incidents i
WHERE i.batch_id = :batch_id
GROUP BY SUBSTR(i.cutoff_utc, 1, 10), i.expected_service
ORDER BY utc_day, causal_service;
