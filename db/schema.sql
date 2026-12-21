-- Northwind Systems helpdesk data model.
-- Loaded by docker compose on first start (see docker-compose.yml).

CREATE TABLE IF NOT EXISTS employees (
    id              SERIAL PRIMARY KEY,
    email           TEXT UNIQUE NOT NULL,
    full_name       TEXT NOT NULL,
    department      TEXT NOT NULL,
    title           TEXT NOT NULL,
    manager_email   TEXT,
    location        TEXT NOT NULL,
    start_date      DATE NOT NULL,
    employment_type TEXT NOT NULL DEFAULT 'full-time'
);

CREATE TABLE IF NOT EXISTS assets (
    id             SERIAL PRIMARY KEY,
    asset_tag      TEXT UNIQUE NOT NULL,
    kind           TEXT NOT NULL,
    model          TEXT NOT NULL,
    assigned_email TEXT REFERENCES employees(email),
    issued_on      DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS tickets (
    id             SERIAL PRIMARY KEY,
    employee_email TEXT NOT NULL REFERENCES employees(email),
    title          TEXT NOT NULL,
    category       TEXT NOT NULL,
    priority       TEXT NOT NULL DEFAULT 'normal',
    description    TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'open',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS tickets_employee_idx ON tickets (employee_email, status);

CREATE TABLE IF NOT EXISTS policy_acknowledgements (
    id             SERIAL PRIMARY KEY,
    employee_email TEXT NOT NULL REFERENCES employees(email),
    policy_slug    TEXT NOT NULL,
    acknowledged_on DATE NOT NULL
);
