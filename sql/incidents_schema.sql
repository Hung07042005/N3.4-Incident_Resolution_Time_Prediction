-- Canonical schema exported from src/db_setup.py CREATE_TABLE_SQL
-- and CREATE_MIGRATIONS_SQL. Pending upgrades are applied by init_db().
CREATE TABLE IF NOT EXISTS incidents (
    ticket_id TEXT PRIMARY KEY NOT NULL CHECK (length(trim(ticket_id)) > 0),
    open_time TIMESTAMP NOT NULL CHECK (length(trim(open_time)) > 0),
    priority TEXT NOT NULL CHECK (priority IN ('P1', 'P2', 'P3', 'P4')),
    incident_type TEXT,
    region TEXT,
    network_layer TEXT,
    affected_customers_est_at_open INTEGER CHECK (
        affected_customers_est_at_open IS NULL OR
        (typeof(affected_customers_est_at_open) = 'integer'
         AND affected_customers_est_at_open >= 0)
    ),
    team_backlog_at_open INTEGER CHECK (
        team_backlog_at_open IS NULL OR
        (typeof(team_backlog_at_open) = 'integer' AND team_backlog_at_open >= 0)
    ),
    status TEXT NOT NULL CHECK (status IN ('Open', 'In Progress', 'Resolved')),
    predicted_ttr_hours REAL CHECK (
        predicted_ttr_hours IS NULL OR
        (typeof(predicted_ttr_hours) IN ('integer', 'real')
         AND predicted_ttr_hours >= 0)
    ),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT,
    actual_ttr_hours REAL,
    assigned_team TEXT
);

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
