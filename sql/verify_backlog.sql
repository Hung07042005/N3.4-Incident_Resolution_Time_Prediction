-- Active backlog for Long. Older tickets appear first within each priority.
SELECT ticket_id, open_time, priority, incident_type, region, network_layer,
       affected_customers_est_at_open, team_backlog_at_open, status,
       predicted_ttr_hours, created_at
FROM incidents
WHERE status IN ('Open', 'In Progress')
ORDER BY priority, open_time, ticket_id;

-- Expected: no rows.
SELECT ticket_id, COUNT(*) AS occurrences
FROM incidents
GROUP BY ticket_id
HAVING COUNT(*) > 1;

PRAGMA integrity_check;
