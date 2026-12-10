-- Grain: one cell per split, ranker, family and source freshness class.
-- Denominators: cases for coverage; answered for precision; answerable for top-1.
-- Only selected ranker results in the published dataset are included.
SELECT i.split, p.ranker, i.family, i.freshness,
       COUNT(*) AS cases,
       SUM(CASE WHEN i.expected_service IS NOT NULL THEN 1 ELSE 0 END) AS answerable,
       SUM(CASE WHEN p.service IS NOT NULL THEN 1 ELSE 0 END) AS answered,
       SUM(CASE WHEN i.expected_service IS NOT NULL AND p.correct = 1 THEN 1 ELSE 0 END) AS top1_hits,
       SUM(CASE WHEN p.service IS NOT NULL AND p.correct = 1 THEN 1 ELSE 0 END) AS correct_answers,
       SUM(CASE WHEN i.expected_service IS NULL AND p.service IS NULL THEN 1 ELSE 0 END) AS appropriate_abstentions,
       SUM(CASE WHEN i.family = 'healthy' THEN 1 ELSE 0 END) AS healthy,
       SUM(CASE WHEN i.family = 'healthy' AND p.service IS NOT NULL THEN 1 ELSE 0 END) AS healthy_false_diagnoses,
       SUM(CASE WHEN p.citation_correct = 1 THEN 1 ELSE 0 END) AS correct_citations,
       COUNT(p.citation_correct) AS citation_opportunities
FROM portfolio_incidents i
JOIN portfolio_predictions p ON i.batch_id = p.batch_id AND i.incident_id = p.incident_id
WHERE i.batch_id = :batch_id
GROUP BY i.split, p.ranker, i.family, i.freshness
ORDER BY i.split, p.ranker, i.family, i.freshness;
