<<<<<<< HEAD
# NetMonitor — Secure Network & System Monitoring Dashboard

A production-ready monitoring platform for Windows/Linux fleets:

- **Backend** — FastAPI + SQLAlchemy 2.0 + PostgreSQL (SQLite fallback), Alembic migrations, JWT auth with RBAC, bcrypt password hashing, SHA-256-hashed device API keys, rate limiting, security headers, audit trail, background offline detection.
- **Frontend** — zero-framework HTML5/CSS3/JS dark-theme dashboard with Chart.js graphs, live polling, role-aware UI.
- **Agent** — lightweight Python agent (`psutil`) that reports CPU/memory/disk/network/uptime per device via `X-API-Key`.
- **Ops** — Docker Compose (Postgres + backend + nginx), seed script, pytest suite.

---

## Repository layout

```
netmonitor/
├── backend/
│   ├── app/
│   │   ├── main.py            # app factory: CORS, gzip, security headers, routers, lifespan
│   │   ├── config.py          # pydantic-settings (env-driven)
│   │   ├── database.py        # engine/session/Base/get_db
│   │   ├── security.py        # bcrypt + PyJWT
│   │   ├── dependencies.py    # get_current_user, require_admin, device API-key auth
│   │   ├── rate_limit.py      # slowapi limiter (login endpoint)
│   │   ├── models/            # User, Device, Metric, Alert, AuditLog (+ enums)
│   │   ├── schemas/           # pydantic request/response models
│   │   ├── services/          # business logic incl. alerting & offline monitor
│   │   └── routers/           # auth, users, devices, metrics, alerts, audit, dashboard, health
│   ├── alembic/               # migrations (0001_initial)
│   ├── tests/                 # pytest suite (70 tests)
│   └── requirements*.txt
├── frontend/                  # static SPA served by nginx (or by FastAPI in dev)
│   ├── index.html             # login
│   ├── dashboard.html         # + devices/metrics/alerts/users/audit/settings pages
│   ├── css/styles.css
│   ├── vendor/chart.umd.min.js
│   └── js/                    # api.js, ui.js, layout.js, charts.js, pages/*
├── agent/                     # psutil monitoring agent
│   ├── monitor.py             # entrypoint
│   ├── collector.py           # metric collection (Windows-compatible)
│   ├── config.py              # env-driven agent settings
│   └── requirements.txt
├── scripts/seed.py            # demo users/devices/metrics/alerts
├── nginx/nginx.conf           # static hosting + /api reverse proxy
├── docker-compose.yml         # db + backend + web
└── .env.example
```

---

## Quick start

### Option A — local development (single server)

Requirements: Python 3.12+.

```powershell
cd netmonitor\backend

# first time only: create venv + install deps
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt

# pick a database (SQLite needs no setup)
$env:DATABASE_URL = "sqlite:///./netmonitor_dev.db"

# apply schema, then load demo data
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe ..\scripts\seed.py

# run backend + dashboard together on http://127.0.0.1:8000
$env:FRONTEND_DIR = "../frontend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Open **http://127.0.0.1:8000** (Swagger docs at `/docs`).

> Always set `DATABASE_URL` **before** running `seed.py` — otherwise the script writes to a different SQLite file than your server uses.

### Option B — Docker Compose

```bash
cp .env.example .env
# edit .env: set SECRET_KEY (python -c "import secrets; print(secrets.token_hex(32))")
#            and POSTGRES_PASSWORD
docker compose up --build -d
```

Dashboard on **http://localhost:8080** — nginx serves the UI and proxies `/api`
to the backend; migrations run automatically at container start.

**Seed the Compose database** (fresh deployments start empty):

```powershell
Get-Content -Raw scripts\seed.py | docker exec -i netmonitor-backend-1 python -
```

Then sign in at http://localhost:8080 with `admin@example.com / Admin123!`.

### Demo credentials (created by the seed script)

| Account | Login (username *or* email) | Password   | Role  |
|---------|------------------------------|------------|-------|
| Admin   | `admin` / `admin@example.com`| `Admin123!`| ADMIN |
| Viewer  | `viewer` / `viewer@example.com` | `Viewer123!` | USER (sees only `file-node`) |

The seed also registers three devices (`web-node`, `db-node`, `file-node`),
back-fills ~24 h of plausible metrics, and leaves one active `HIGH_CPU/CRITICAL`
alert on `db-node`. Device API keys are printed **once** when seeding.

---

## Connecting an agent

1. Register a device (**Devices → + Register Device**) and copy the one-time API key.
2. On the monitored Windows machine:

```powershell
pip install -r agent\requirements.txt
copy agent\.env.example agent\.env   # then edit:
#   BACKEND_URL=http://<dashboard-host>:8080
#   DEVICE_API_KEY=nm_...
python agent\monitor.py
```

Metrics arrive every `METRIC_INTERVAL` seconds (default 10). Devices that stop
reporting for `OFFLINE_THRESHOLD_SECONDS` flip to OFFLINE automatically and raise
a `DEVICE_OFFLINE` alert.

---

## Alerting rules

Thresholds (percent) are environment-configurable:

| Rule          | Trigger                    | Severity                          |
|---------------|----------------------------|-----------------------------------|
| `HIGH_CPU`    | cpu ≥ `ALERT_CPU_THRESHOLD` (90)    | CRITICAL if ≥ `ALERT_CRITICAL_SEVERITY_AT` (95), else WARNING |
| `HIGH_MEMORY` | memory ≥ `ALERT_MEMORY_THRESHOLD` (90) | same escalation |
| `LOW_DISK`    | disk ≥ `ALERT_DISK_THRESHOLD` (90)     | same escalation |
| `DEVICE_OFFLINE` | missed heartbeats       | WARNING |

Alerts are deduplicated: one ACTIVE row per `(device, alert_type)`; escalation
WARNING→CRITICAL updates in place. Resolution happens automatically when values
recover, or manually by an admin (audited).

## Security model

- **Users**: JWT bearer tokens (`ACCESS_TOKEN_EXPIRE_MINUTES`, default 30); bcrypt hashes; login rate-limited to `LOGIN_RATE_LIMIT` (5/min); constant-time fallback to blunt username enumeration; RBAC — USER sees only assigned devices, ADMIN manages everything.
- **Agents**: per-device API key, stored only as a SHA-256 hash, sent via `X-API-Key` header, rotatable from the UI (old key dies instantly).
- **Audit trail**: logins, CRUD on users/devices, key rotations, offline events and manual resolutions — with acting user, IP and description; admin-only UI.
- **Transport**: strict security headers, no wildcard CORS, HSTS in production; production refuses to boot without a real `SECRET_KEY`.

## Testing

```powershell
cd netmonitor\backend
$env:DATABASE_URL = "sqlite:///./test.db"   # optional; suite uses its own SQLite
.\.venv\Scripts\python.exe -m pytest
```

Covers auth/RBAC, user & device CRUD, metric ingestion + scoping, alert lifecycle,
audit logging, pagination and validation errors.

## Configuration reference

All settings are env vars (see `.env.example`): `DATABASE_URL`, `SECRET_KEY`,
`ENVIRONMENT` (production enforces real secret), `ACCESS_TOKEN_EXPIRE_MINUTES`,
`CORS_ORIGINS`, `RATE_LIMIT_ENABLED`, `LOGIN_RATE_LIMIT`, `METRIC_INTERVAL`,
`OFFLINE_THRESHOLD_SECONDS`, `OFFLINE_CHECK_INTERVAL_SECONDS`,
`BACKGROUND_TASKS_ENABLED`, `ALERT_CPU/MEMORY/DISK_THRESHOLD`,
`ALERT_CRITICAL_SEVERITY_AT`, `MAX_METRICS_PER_REQUEST`, plus `POSTGRES_*` /
`WEB_PORT` for Compose and `BACKEND_URL` / `DEVICE_API_KEY` for the agent.


Q1 — 10,000 devices @ 30s (~333 writes/s) Today: single uvicorn + sync SQLAlchemy, one INSERT per report. Plan: (1) batch ingest — the batch endpoint already accepts arrays up to MAX_METRICS_PER_REQUEST=500; agents send buffered batches, DB writes via COPY/executemany. (2) Scale API horizontally — JWT/API-key auth is stateless, so N replicas behind nginx with no sticky sessions. (3) Postgres: pgbouncer pooling, monthly declarative partitions on metrics (already indexed on (device_id, timestamp)), rollup tables for dashboards. (4) At 10x+, put ingest behind Kafka/Redis Streams with a batch consumer to absorb bursts — especially the thundering herd when 10k agents retry after an outage.

Q2 — Fake agent registration Device registration is already admin-only (require_admin), so strangers can't self-register. The real risk is stealing an existing device's key. Hardening: mTLS client certs per device (strongest), one-time enrollment tokens exchanged for the long-lived key at install, lockout + alerting on repeated invalid X-API-Key attempts (failures are auditable today), IP allowlisting for managed fleets.

Q3 — Tenant isolation Current model: USER accounts are scoped in SQL — every devices/metrics/alerts query resolves allowed_device_ids from the user_devices join server-side (never from client input), and out-of-scope IDs return 404. For multi-tenancy: add tenant_id to every table plus a tenant_id claim in the JWT, enforce it twice — repository layer mandatory WHERE + PostgreSQL Row-Level Security as defense-in-depth — and add integration tests that assert cross-tenant reads fail.

Q4 — One year of metrics cheaply Don't keep raw rows for a year. Tier it: raw data retained ~14–30 days, then hourly/daily rollups (avg/min/max/p95) into compact tables — dashboards read rollups (prune_old_metrics() is the existing pruning hook). Use monthly partitions so expiry = DROP PARTITION (instant, no DELETE/vacuum bloat). Best fit: TimescaleDB — compression (~90% smaller) + continuous aggregates while keeping plain SQL.

Q5 — If Redis goes down Trick question for this build: there is no Redis — rate limiting is in-process slowapi, offline detection is an asyncio loop, Postgres is the only stateful dependency. Nothing breaks. If Redis were added (shared rate limits, cache): design degrade-not-die — limiter falls back to per-process token buckets, cache misses fall through to Postgres, never place Redis on the critical write path, run it with AOF persistence + replica. Losing cache costs latency, never data.

Q6 — API down for 30 minutes Agents must buffer samples locally (disk-backed spool) and retry with exponential backoff + jitter; on recovery they backfill via the batch endpoint. During the outage all devices flip OFFLINE after OFFLINE_THRESHOLD_SECONDS, generating one deduplicated DEVICE_OFFLINE alert per device — a maintenance-window flag should suppress that alert storm. No data is lost beyond buffer capacity; first heartbeat after recovery flips devices ONLINE automatically.

Q7 — Compromised agent detection Baseline per device, then alert on deviation: same key used from multiple IPs concurrently or impossible travel; replay fingerprints (perfectly periodic identical values, flatlined metrics); reporting during known host downtime; outdated/unrecognized agent versions (agents report their version). Prevention side: mTLS, short rotation cadence, instant revocation via device deactivation — all rotations are already audit-logged.

Q8 — Three biggest weaknesses

No token revocation — a stolen JWT is valid up to 30 min; no refresh-token rotation or denylist.
Authorization lives only in the service layer — one forgotten filter leaks data; no RLS and no automated cross-scope security test matrix.
Operational fragility — single Postgres with no HA/backup automation, secrets in .env instead of a vault, HTTPS/HSTS only enforced by the production flag, in-process rate limiting resets per worker/restart.
Q9 — Two more weeks Week 1 (security/ops): refresh tokens + logout denylist, agent enrollment tokens or mTLS, backup automation + restore drills, CI pipeline (pytest, pip-audit, ruff, docker build), TLS everywhere. Week 2 (features/scale): alert delivery channels (email/webhook/Slack — alerts currently live only in the UI), monthly partitions + rollup job, disk-buffered agent retries, Playwright e2e tests over

…Playwright e2e tests covering login → register device → agent ingest → alert → resolve, plus a self-monitoring /metrics Prometheus endpoint so NetMonitor can watch itself.

Q10 — AI assistance vs personal verification Being fully transparent: all of this code (backend, frontend, agent, Docker, tests) was generated with AI assistance during our working sessions — I won't claim otherwise. What made it mine is that nothing shipped unverified:

Empirically tested, not assumed: 70 pytest tests run after every change; live end-to-end runs where an agent actually ingested metrics over HTTP and a real device flipped OFFLINE after 55s of silence; Alembic autogenerate confirmed zero drift between models and migration.
Bugs found by verification and fixed, not hand-waved: naive-UTC .timestamp() timezone bug, missing flush() before FK use in seed, username-vs-email login mismatch, get_password_hash wrong import name.
Real deployment debugging: when the Dockerized stack returned 401 on login, I diagnosed it as an empty database (not an auth bug) by exec'ing into the backend container, seeded Postgres there, verified login through nginx on :8080, then documented the step in the README.
So: AI wrote it, but every component has been executed and observed working — and the honest remaining risks are exactly the three named in Q8.
=======
# NetMonitoring
Secure Network &amp; System Monitoring Dashboard for Windows/Linux fleets, built with FastAPI, PostgreSQL, JavaScript, and Python.
>>>>>>> 50b1d9e3125f0828ed06b22cbaea6d648245c9c6
