# Nectarit — Accommodation Management System

> **Enterprise Staff Housing, Allocation, Maintenance, Billing & AI Operations Platform**

[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)](#technology-stack--why-it-was-chosen)
[![React 19](https://img.shields.io/badge/Frontend-React%2019%20%2B%20TypeScript-61DAFB?style=flat-square&logo=react&logoColor=111)](#technology-stack--why-it-was-chosen)
[![PostgreSQL 16](https://img.shields.io/badge/Database-PostgreSQL%2016%20(btree__gist)-336791?style=flat-square&logo=postgresql&logoColor=white)](#visual-database-design)
[![Docker Compose](https://img.shields.io/badge/Deploy-Docker%20Compose-2496ED?style=flat-square&logo=docker&logoColor=white)](#quick-start-clean-machine-with-docker)

Nectarit replaces fragmented staff-housing spreadsheets with a unified, role-based accommodation platform backed by PostgreSQL exclusion constraints, prorated monthly billing, resident QR maintenance self-service, Excel bulk onboarding, and explainable AI bed matching & occupancy forecasting.

---

### Quick Navigation

[Problem & Features](#problem-statement--features) · [Tech Stack](#technology-stack--why-it-was-chosen) · [Architecture](#system-architecture) · [Database Visuals](#visual-database-design) · [Quick Start](#quick-start-clean-machine-with-docker) · [Env Vars](#environment-variables) · [Roles & Demo Login](#account-provisioning--rbac-matrix) · [API Docs](#api-reference) · [Tests & CI](#automated-testing--ci-pipeline) · [Limitations](#assumptions--known-limitations)

---

## Problem Statement & Features

### What Problem Does This Solve?
Managing company staff housing across multi-floor buildings creates recurring operational failures when handled manually:
- **Double-bookings & overlapping stays** when two coordinators assign the same bed simultaneously.
- **Policy & safety violations** (allocating rooms under maintenance, mismatched gender policies, or expired contracts).
- **Billing errors** from manual partial-month proration, leap-year February calculations, or mid-month room transfers.
- **Slow maintenance triage** without knowing which room or resident reported an issue.
- **No capacity visibility** when upcoming contract endings and hiring plans collide.

### Platform Highlights

| Area | Implemented Capabilities |
| --- | --- |
| **Security & Roles** | Single primary `admin` (`uq_users_single_admin` partial unique index), multiple `accommodation_manager` accounts, unified `resident` portal, Argon2id password hashing, JWT bearer tokens invalidated on deactivation/role change. |
| **Property Structure** | `Building → Floor → Room → Bed` hierarchy with building & room `gender_policy` and room `amenities`. Seeded **5-floor `BLOCK A (Alpha Residence)`** (Floors `0–4`, `35` rooms, `63` beds) across `single`, `double`, and `shared` facilities. |
| **Allocations Engine** | Reserve, check-in, check-out, room transfer, and cancel. Enforces `FOR UPDATE` row locks + PostgreSQL `EXCLUDE USING gist` overlap constraints per bed and per employee. |
| **Computed Availability** | `GET /api/v1/beds/available` calculates real vacancy from date overlaps, maintenance blocks, `room_type`, and building/room gender rules. |
| **Resident QR & Maintenance** | Residents access **My room QR** (`GET /api/v1/room-qr/my-room`) generating ISO SVG QR codes (`segno`) wired to `/quick-maintenance/{room_id}`. Complaints flow straight to Admin/Manager Maintenance with `reporter_name` & `reporter_email`. |
| **Prorated Finance** | Inclusive-day monthly rent (`monthly_rent × charged_days / total_days`), leap-year February accuracy, mid-month transfer splits, duplicate billing prevention, and `draft → generated → paid / cancelled` workflow. |
| **Inventory & Onboarding** | Asset stock tracking, allocation check-in/check-out handovers with condition tracking, and Admin Excel bulk resident import (`.xlsx` template download, dry-run, commit). |
| **AI & Forecasting** | Hybrid AI engine supporting optional Google Gemini or OpenAI-compatible LLMs (`AI_PROVIDER`) with automatic deterministic/rule-based fallback for natural-language bed search, explainable bed recommendations, and 90-day occupancy forecasting. |

<details>
<summary><strong>Interactive Role Walkthroughs (Click to expand each role's portal flow)</strong></summary>

#### 1. Admin Flow
1. Manage manager and resident user accounts (`Users` — single-Admin constraint enforced).
2. Create/update/deactivate buildings, floors, rooms, and beds (`Property`).
3. Onboard staff in bulk via Excel `.xlsx` (`Bulk import` — dry-run preview then commit).
4. Oversee allocations, inventory items/handovers, approve/mark rent statements **Paid** or **Cancel** (`Finance`), and review AI forecasts/recommendations.

#### 2. Accommodation Manager Flow
1. View dashboard KPIs (`occupancy %`, vacant beds, upcoming 14-day check-outs, open maintenance).
2. Use **AI search** (`"free beds in BLOCK A for 2 women"`) or **AI bed recommender** for optimal bed placement.
3. Reserve, check-in, transfer, and check-out residents (`Allocations`), and issue/return room inventory (`Inventory`).
4. Triage resident maintenance complaints (including QR reports), assign technicians/managers, update statuses with resolution notes, and generate monthly rent statements.

#### 3. Resident Flow
1. View personal dashboard (`My accommodation`), employee summary, current bed, and monthly rent.
2. View **My room QR** (`My room QR` or top of `Maintenance`) and click/scan to open the quick maintenance complaint form (`/quick-maintenance/{room_id}`).
3. Track maintenance request status, view issued room inventory handovers, and check prorated monthly statements (`My statements`).

</details>

---

## Technology Stack & Why It Was Chosen

| Layer | Technology | Why It Was Chosen |
| --- | --- | --- |
| **Frontend** | React 19 + TypeScript, Vite, React Router | Strict static typing prevents API contract bugs; Vite delivers instant dev HMR and lightweight production bundles. |
| **Styling** | Custom Responsive CSS | Zero runtime CSS bloat; full control over desktop/mobile responsive grids, animations, and print styles. |
| **Backend** | Python FastAPI | Fast REST API development, automatic OpenAPI/Swagger generation, and native dependency injection for RBAC. |
| **Database** | PostgreSQL 16 (`btree_gist`) | Strong ACID transactions plus native `EXCLUDE USING gist` (`daterange`) to block double-bookings even under race conditions. |
| **ORM / Migrations** | SQLAlchemy 2 + Alembic | Explicit `with_for_update()` locking, `selectinload()` relationship hydration, and clean versioned schema migrations. |
| **Validation** | Pydantic v2 | Authoritative input sanitization and uniform `422` validation errors across every endpoint. |
| **Auth & Hashing** | JWT (`PyJWT`) + Argon2id (`pwdlib`) | Stateless bearer auth paired with DB user-status verification and memory-hard Argon2id password hashing. |
| **QR & Excel** | `segno`, `openpyxl` | Pure-Python vector SVG QR codes (zero third-party QR API latency) and native `.xlsx` template/import parsing. |
| **Testing** | `pytest`, `httpx` `TestClient` | Automated end-to-end integration tests running against PostgreSQL constraints and RBAC policies. |
| **Containers** | Docker, Docker Compose, Nginx | Single-command reproducible stack (`db`, `backend`, `frontend`) with automated migrations and seeding. |
| **AI Engine** | Optional Gemini / OpenAI LLM + deterministic rule engine | Uses external LLM (`AI_PROVIDER`) for NL query parsing & insights when an API key is set, automatically falling back to deterministic rule scoring/forecasting with zero bypassed DB policies. |

---

## System Architecture

### Architecture Diagram

![System Architecture Diagram](docs/images/architecture-diagram.png)

### Component Overview

```mermaid
flowchart LR
    U["Client Browser / Mobile"] --> FE["Frontend Container (Nginx + React 19 :5173)"]
    FE -->|"/api/v1/* proxy"| BE["FastAPI Backend (:8000)"]
    BE --> SEC["JWT Auth + RBAC Guards"]
    SEC --> API["Versioned Routers (/api/v1/*)"]
    API --> SVC["Services (availability_service, auth_service)"]
    API --> AI["AI Modules (recommendation, nl_search, forecasting)"]
    SVC --> DB[("PostgreSQL 16 + btree_gist (:5432)")]
    AI --> DB
    API --> DB
```

### Concurrency-Safe Allocation Flow

```mermaid
sequenceDiagram
    actor M as Admin / Manager
    participant API as FastAPI (/allocations)
    participant SVC as Availability & Policy Checks
    participant DB as PostgreSQL 16

    M->>API: POST /api/v1/allocations (bed_id, employee_id, dates)
    API->>DB: Verify JWT, active user, role (admin/manager)
    API->>DB: SELECT ... FOR UPDATE (Employee & Bed rows)
    API->>SVC: Check contract dates, gender policy, room status
    SVC->>DB: INSERT Allocation (status = reserved)
    Note over DB: GiST Exclusion Constraints verify<br/>no date overlap on bed_id or employee_id
    DB-->>API: 201 Created (or 409 Conflict on overlap)
    API-->>M: Allocation response + updated bed status
```

---

## Visual Database Design

### Complete Database ER Diagram

![Database ER Design Diagram](docs/images/database-er-diagram.png)

To keep the schema crystal clear, the detailed breakdown below is organized into **two focused visual views**:
1. **Property Hierarchy, Residents & Billing**
2. **Operations, Maintenance, Inventory & Workforce Planning**

### 1. Property Hierarchy (`Building → Floor → Room → Bed`)

```text
  Building (BLOCK A: Alpha Residence)
     └── Floor (0: Ground .. 4: Fourth)
            ├── Room (single · 1 bed  · male / female / mixed)
            ├── Room (double · 2 beds · male / female / mixed)
            └── Room (shared · 4 beds · male / female / mixed)
                   └── Bed (monthly_rent, status) ◄── Allocation (GiST date lock)
```

### 2. Core ER Diagram — Property, Residents, Allocations & Billing

```mermaid
erDiagram
    users ||--o| employees : "1:1 account link"
    buildings ||--o{ floors : "1:N has floors"
    floors ||--o{ rooms : "1:N contains rooms"
    rooms ||--o{ beds : "1:N contains beds"
    employees ||--o{ allocations : "1:N assigned"
    beds ||--o{ allocations : "1:N booked"
    allocations ||--o{ rent_statements : "1:N billed"
    employees ||--o{ rent_statements : "1:N statements"

    users {
        uuid id PK
        string email UK
        string role
        boolean is_active
    }
    employees {
        uuid id PK
        uuid user_id FK
        string employee_code UK
        string gender
        date contract_start_date
        date contract_end_date
    }
    buildings {
        uuid id PK
        string code UK
        string gender_policy
        numeric worksite_distance_km
        boolean is_active
    }
    floors {
        uuid id PK
        uuid building_id FK
        int floor_number
        string name
    }
    rooms {
        uuid id PK
        uuid floor_id FK
        string room_number
        string room_type
        int capacity
        string gender_policy
        string amenities
        string status
    }
    beds {
        uuid id PK
        uuid room_id FK
        string bed_number
        numeric monthly_rent
        string status
    }
    allocations {
        uuid id PK
        uuid employee_id FK
        uuid bed_id FK
        date start_date
        date end_date
        string status
    }
    rent_statements {
        uuid id PK
        uuid allocation_id FK
        uuid employee_id FK
        date billing_period_start
        date billing_period_end
        int charged_days
        numeric amount_due
        string status
    }
```

### 3. Operations ER Diagram — Maintenance, Inventory & Hiring Forecast

```mermaid
erDiagram
    rooms ||--o{ maintenance_requests : "1:N target room"
    users ||--o{ maintenance_requests : "reported_by / assigned_to"
    rooms ||--o{ inventory_items : "1:N room stock"
    allocations ||--o{ inventory_handovers : "1:N resident handover"
    inventory_items ||--o{ inventory_handovers : "1:N asset issued"

    maintenance_requests {
        uuid id PK
        uuid room_id FK
        uuid reported_by FK
        uuid assigned_to FK
        string priority
        string status
        text resolution_notes
    }
    inventory_items {
        uuid id PK
        uuid room_id FK
        string asset_tag UK
        string item_name
        int quantity
    }
    inventory_handovers {
        uuid id PK
        uuid allocation_id FK
        uuid inventory_item_id FK
        int quantity_issued
        int quantity_returned
        string return_condition
    }
    hiring_plans {
        uuid id PK
        string department
        int planned_headcount
        date expected_start_date
        string status
    }
```

<details>
<summary><strong>Table Constraints & Integrity Rules (12 Tables)</strong></summary>

| Table | Key Constraints & DB Guards |
| --- | --- |
| `users` | Unique lowercase email (`ix_users_email`), partial unique index `uq_users_single_admin` (`role = 'admin'`). |
| `employees` | Unique `employee_code`, optional unique `user_id` (`ON DELETE SET NULL`), valid contract dates check. |
| `buildings` | Case-insensitive unique building `code`, `gender_policy` in `('male', 'female', 'mixed')`, non-negative `worksite_distance_km`. |
| `floors` | Unique `(building_id, floor_number)` (`ON DELETE CASCADE` from building). |
| `rooms` | Unique `(floor_id, room_number)`, `capacity > 0`, `gender_policy` in `('male', 'female', 'mixed')`. |
| `beds` | Unique `(room_id, bed_number)`, `monthly_rent >= 0`. |
| `allocations` | `EXCLUDE USING gist` on `(bed_id WITH =, daterange(start_date, end_date, '[)') WITH &&)` and `(employee_id WITH =, daterange(...))` for `reserved`/`active` stays. |
| `rent_statements` | Unique `(allocation_id, billing_period_start, billing_period_end)`, `0 <= charged_days <= total_days`, `amount_due >= 0`. |
| `maintenance_requests` | Links `room_id`, `reported_by`, and optional `assigned_to`; strict status transition machine. |
| `inventory_items` | Case-insensitive unique `asset_tag`, `quantity >= 0`. |
| `inventory_handovers` | `0 <= quantity_returned <= quantity_issued`, protected history (`ON DELETE RESTRICT`). |
| `hiring_plans` | Positive `planned_headcount`, used with active allocations in occupancy forecasting. |

</details>

---

## Quick Start (Clean Machine with Docker)

### Prerequisites
- **Docker Desktop** (or Docker Engine + Docker Compose v2) running on your machine.
- **Ports `5173`, `8000`, and `5432`** free on `localhost`.
- **Docker Hub account** (free) — log in once to avoid pull rate limits:
  ```bash
  docker login
  ```
  > Without login, Docker Hub limits anonymous pulls to 100 per 6 hours per IP. If you see `Error response from daemon: No such image`, this is why — log in and re-run `docker compose up -d --build`.

---

### Step 1: Go to the Project Root
Open a terminal (PowerShell on Windows, or Terminal on macOS/Linux) inside the repository folder:

```bash
cd accommodation-management
```

### Step 2: Create `.env` from `.env.example`
Copy the template file:

```bash
cp .env.example .env
```

**Generate a secure JWT secret key** (must be at least 64 characters):

```bash
# Python (works on any OS where Python is installed)
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

Copy the printed output and paste it as the value for `JWT_SECRET_KEY` below.

Open `.env` and update **these required lines** before starting Docker:

```env
# Database password (pick any strong password)
POSTGRES_PASSWORD=StrongDbPassword#2026

# Must be at least 64 characters long — generate one with:
#   python -c "import secrets; print(secrets.token_urlsafe(64))"
JWT_SECRET_KEY=<paste generated key here>

# Initial login accounts created automatically on first startup (RUN_SEED=true)
SEED_ADMIN_EMAIL=admin@accommo.io
SEED_ADMIN_PASSWORD=Admin@Accommo2026!
SEED_MANAGER_PASSWORD=Manager@Accommo2026!
SEED_RESIDENT_PASSWORD=Resident@Accommo2026!

# Optional: enable external Gemini or OpenAI LLM (leave blank to use built-in deterministic AI)
AI_PROVIDER=auto
GEMINI_API_KEY=
```

*(Note: If you set `RUN_SEED=false`, run `docker compose exec backend python scripts/create_admin.py` after Step 3 to create the single Admin account interactively.)*

### Step 3: Build and Start All Containers
Run one command from the root folder:

```bash
docker compose up -d --build
```

Docker will automatically:
1. Start PostgreSQL 16 (`accommodation_db`) and wait until it is healthy.
2. Start FastAPI (`accommodation_backend`), run `alembic upgrade head`, run `python scripts/seed.py`, and launch Uvicorn on port `8000`.
3. Build and serve the React 19 UI via Nginx (`accommodation_frontend`) on port `5173`.

### Step 4: Verify Everything Is Running
Check container status:

```bash
docker compose ps
```

Wait until `accommodation_db` shows `healthy` and `accommodation_backend` / `accommodation_frontend` show `Up`, then open:

| Service | URL |
| --- | --- |
| **Web Portal (Sign in here)** | `http://localhost:5173` |
| **Backend API** | `http://localhost:8000` |
| **Swagger UI (API Docs)** | `http://localhost:8000/docs` |
| **ReDoc (API Docs)** | `http://localhost:8000/redoc` |
| **Health Probes** | `http://localhost:8000/health/live` · `http://localhost:8000/health/ready` |

---

### Everyday Docker Commands Cheat Sheet

| Goal | Command |
| --- | --- |
| **Start / rebuild after code or `.env` changes** *(keeps DB data)* | `docker compose up -d --build` |
| **Stop all containers** *(keeps DB data)* | `docker compose down` |
| **Complete reset from scratch** *(wipes DB & re-seeds fresh)* | `docker compose down -v` then `docker compose up -d --build` |
| **Check running containers** | `docker compose ps` |
| **View live backend/frontend logs** | `docker compose logs -f backend frontend` |
| **Run full backend test suite** | `docker compose exec -T backend python -m pytest -q` |
| **Create Admin manually (if not seeded)** | `docker compose exec backend python scripts/create_admin.py` |
| **Re-run DB migrations manually** | `docker compose exec -T backend alembic upgrade head` |
| **Re-run seed script manually** | `docker compose exec -T backend python scripts/seed.py` |

<details>
<summary><strong>Optional: Local Vite Dev Mode & Makefile Shortcuts</strong></summary>

```bash
# Run frontend dev server with hot reload (outside Docker)
cd frontend
npm install
npm run dev
```

If `make` is installed, shortcuts exist in `Makefile`: `make up`, `make down`, `make logs`, `make ps`, `make test`, `make migrate`, `make seed`, `make clean`.

</details>

---

## Environment Variables

| Variable | Example / Default | Purpose |
| --- | --- | --- |
| `POSTGRES_USER` | `accommodation_user` | PostgreSQL user |
| `POSTGRES_PASSWORD` | *(required)* | PostgreSQL password |
| `POSTGRES_DB` | `accommodation_db` | Database name |
| `POSTGRES_HOST` | `db` | Database hostname (`db` inside Docker network) |
| `POSTGRES_PORT` | `5432` | Internal PostgreSQL port |
| `JWT_SECRET_KEY` | *(required, ≥ 64 chars)* | Signing secret for JWT bearer tokens |
| `JWT_ALGORITHM` | `HS256` | Token signature algorithm |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `30` | Access token expiry (1–1440 min) |
| `FRONTEND_BASE_URL` | `""` | Optional public/LAN URL fallback for QR code generation |
| `RUN_SEED` | `true` | Toggle startup seeding (`true` / `false`) |
| `DB_PORT` | `5432` | Host port exposed for PostgreSQL |
| `BACKEND_PORT` | `8000` | Host port exposed for FastAPI |
| `FRONTEND_PORT` | `5173` | Host port exposed for Nginx SPA |
| `SEED_ADMIN_EMAIL` | `admin@example.com` | Primary Admin email when seeding a fresh DB |
| `SEED_ADMIN_NAME` | `System Admin` | Primary Admin full name |
| `SEED_ADMIN_PASSWORD` | *(env secret)* | Primary Admin password (required if no Admin exists) |
| `SEED_USER_DOMAIN` | `accommo.io` | Domain for seeded manager & resident demo accounts |
| `SEED_MANAGER_PASSWORD` | *(env secret)* | Password for newly created demo managers (random strong fallback if omitted) |
| `SEED_RESIDENT_PASSWORD` | *(env secret)* | Password for newly created demo residents (random strong fallback if omitted) |
| `AI_PROVIDER` | `auto` | AI provider selection (`auto`, `gemini`, `openai`, `none`) — falls back to deterministic rules when no key is set |
| `GEMINI_API_KEY` | *(optional secret)* | Google Gemini API key used when `AI_PROVIDER` is `gemini` or `auto` |
| `OPENAI_API_KEY` | *(optional secret)* | OpenAI-compatible API key used when `AI_PROVIDER` is `openai` or `auto` |
| `AI_API_KEY` | *(optional secret)* | Generic override API key for custom `AI_PROVIDER` endpoints |
| `AI_MODEL` | *(auto)* | Optional model override (defaults to `gemini-2.5-flash` or `gpt-4o-mini`) |
| `AI_BASE_URL` | *(optional)* | Custom base URL for OpenAI-compatible/self-hosted LLMs (e.g. Ollama/vLLM) |
| `AI_TIMEOUT_SECONDS` | `6.0` | Request timeout before gracefully falling back to deterministic AI logic |

---

## Account Provisioning & RBAC Matrix

> [!NOTE]
> No passwords are hardcoded in source code. On a fresh database (`RUN_SEED=true`), `seed.py` creates all accounts below using the values you put in `.env` (or generates random 16-character passwords if `SEED_MANAGER_PASSWORD` / `SEED_RESIDENT_PASSWORD` are omitted).

### Ready-to-Use Seeded Login Accounts (Using Step 2 `.env` Example Values)

If you used the example `.env` values from **Step 2** (`SEED_USER_DOMAIN=accommo.io`), you can immediately sign in at `http://localhost:5173` with:

> [!IMPORTANT]
> **The Admin email is whatever you set as `SEED_ADMIN_EMAIL` in your `.env` file.**
> If you copied `.env.example` without changes, it is `admin@accommo.io`.
> Manager and resident emails use the domain in `SEED_USER_DOMAIN` (default: `accommo.io`).
> **These accounts do not exist until `docker compose up` runs for the first time** — they are created from your `.env` values during the seed step.

| Role | Email | Password (`.env.example` defaults) | Profile & Best Demo Use Case |
| --- | --- | --- | --- |
| **Admin** *(1 primary)* | `admin@accommo.io` | `Admin@Accommo2026!` | Full admin access: Users, Bulk Excel Import, Property setup, Finance **Mark Paid** |
| **Accommodation Manager** *(3 accounts)* | `manager1@accommo.io` *(also `manager2@`, `manager3@`)* | `Manager@Accommo2026!` | Arjun Nair (`manager1`) — AI Search, Bed Recommender, Forecast, Allocations, Maintenance triage |
| **Resident (Active Stay)** | `resident1@accommo.io` | `Resident@Accommo2026!` | Rahul Sharma (`EMP-0001`, Engineering) — active room allocation, **My Room QR**, rent statements |
| **Resident (Female Active)** | `resident2@accommo.io` | `Resident@Accommo2026!` | Priya Verma (`EMP-0002`, Engineering) — active stay & personal statements |
| **Resident (Reserved)** | `resident4@accommo.io` | `Resident@Accommo2026!` | Karthik Suresh (`EMP-0004`, Operations) — reserved booking ready for Manager **Check-in** demo |
| **Resident / Employee (Unallocated)** | `employee1@accommo.io` *(also `resident7@`, `resident8@`)* | `Resident@Accommo2026!` | Meera Iyer (`EMP-0009`, Engineering) — no current bed, ideal for **AI Bed Recommendation** & new allocation demo |

*(Additional seeded residents: `resident3@accommo.io`, `resident5@accommo.io`, `resident6@accommo.io` — all share `SEED_RESIDENT_PASSWORD`.)*

### Other Provisioning Options
- **CLI Admin Setup (for production with `RUN_SEED=false`):**
  ```bash
  docker compose exec backend python scripts/create_admin.py
  ```
- **Public Registration:** `POST /api/v1/auth/register` always creates a `resident` account linked to an existing employee code or email.

### Permission Matrix

| Module | Admin | Accommodation Manager | Resident |
| --- | --- | --- | --- |
| **Users (`/users`)** | Create (non-admin), View, Update, Activate/Deactivate | Denied (`403`) | Denied (`403`) |
| **Bulk Import (`/bulk-import`)** | Template, Dry-run & Commit `.xlsx` import | Denied (`403`) | Denied (`403`) |
| **Property (`/property`)** | Create, View, Update, Deactivate/Delete | View (read-only) | View (read-only) |
| **Employees (`/employees`)** | Create, View all, Update, Deactivate | View all | Own profile (`/employees/me`) |
| **Allocations (`/allocations`)** | Create, View all, Check-in/out, Transfer, Cancel | Create, View all, Check-in/out, Transfer, Cancel | Own allocations (read-only) |
| **Maintenance (`/maintenance`)** | View all (+ reporter info), Create, Assign, Update status | View all (+ reporter info), Create, Assign, Update status | Create & view own requests |
| **My Room QR (`/room-qr`)** | Hidden from Admin portal | Hidden from Manager portal | View own allocated room QR & open `/quick-maintenance/:roomId` |
| **Inventory (`/inventory`)** | Manage items & view/record all handovers | Manage items & view/record all handovers | View items & own handovers |
| **Finance (`/finance`)** | Create, View all, Generate, **Mark Paid**, **Cancel** | Create, View all, Generate | Own monthly statements (read-only) |
| **Hiring Plans, Forecast & AI** | Full access | Full access | Own summary stats only |

---

## API Reference

All endpoints are versioned under `/api/v1` and documented interactively at `/docs` and `/redoc`.

<details>
<summary><strong>Expand Endpoint Directory (/api/v1/*)</strong></summary>

| Domain | Endpoints |
| --- | --- |
| **Auth & Users** | `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `GET/POST /users`, `PATCH /users/{id}` |
| **Property** | CRUD `/buildings`, `/floors`, `/rooms`, `/beds`, `GET /beds/available` |
| **Employees & Import** | `GET/POST /employees`, `GET /employees/me`, `PATCH/DELETE /employees/{id}`, `GET /import/residents/template`, `POST /import/residents` |
| **Allocations** | `GET/POST /allocations`, `POST /allocations/{id}/check-in`, `POST /allocations/{id}/check-out`, `POST /allocations/{id}/transfer`, `POST /allocations/{id}/cancel` |
| **Maintenance & QR** | `GET/POST /maintenance`, `GET /maintenance/assignees`, `PATCH /maintenance/{id}/assign`, `PATCH /maintenance/{id}/status`, `GET /room-qr/my-room`, `GET /room-qr/{room_id}`, `GET /room-qr/{room_id}/svg` |
| **Inventory** | `GET/POST/PATCH/DELETE /inventory/items`, `GET/POST /inventory/handovers`, `POST /inventory/handovers/{id}/return` |
| **Finance** | `GET/POST /finance/statements`, `GET /finance/statements/{id}`, `PATCH /finance/statements/{id}/generate`, `PATCH /finance/statements/{id}/pay`, `PATCH /finance/statements/{id}/cancel` |
| **Hiring, Forecast & AI** | CRUD `/hiring-plans`, `GET /forecast/occupancy`, `POST /ai/recommend-beds`, `POST /ai/search`, `GET /ai/occupancy-forecast` |
| **Dashboards** | `GET /dashboard/overview`, `GET /dashboard/occupancy`, `GET /dashboard/upcoming-checkouts`, `GET /dashboard/maintenance` |

</details>

See [`ARCHITECTURE_AND_DESIGN_NOTES.md`](ARCHITECTURE_AND_DESIGN_NOTES.md) for concurrency, proration, security, and hybrid AI design rationale, and [`Nectarit_Accommodation_Management_System_Report.docx`](Nectarit_Accommodation_Management_System_Report.docx) for the complete Word summary report.

---

## Automated Testing

Run tests and builds locally:

```bash
# Backend suite inside Docker Compose
make test
# or: docker compose exec -T backend python -m pytest -q

# Frontend lint & production build
npm --prefix frontend run lint
npm --prefix frontend run build
```

<details>
<summary><strong>Test Suite Coverage Breakdown (backend/tests/)</strong></summary>

- `test_auth.py`, `test_users_rbac_and_audit.py`, `test_resident_security.py`: Single-admin restriction, Argon2id + JWT expiration/tampering, inactive user blocking, RBAC permissions, and resident object-level data isolation.
- `test_buildings.py`, `test_beds_available.py`, `test_registration_link.py`: Building/floor/room/bed validation, room `amenities`, building & room `gender_policy` enforcement, `room_type` vacancy filtering, and registration linking.
- `test_allocations.py`: Concurrent double-booking prevention, date boundaries, gender policy enforcement, maintenance locks, transfers, and cancellations.
- `test_maintenance.py`, `test_inventory.py`, `test_finance_charges.py`: Maintenance state machine + row locking, inventory stock bounds, and inclusive-day prorated billing (including leap-year February & mid-month transfers).
- `test_ai.py`, `test_bonus_features.py`: AI bed recommendations, NL search, occupancy forecasting (LLM + fallback), Resident room QR (`my-room` & reporter tracking), and Excel bulk import dry-run/commit.

</details>

---

## Assumptions & Known Limitations

- **Hybrid AI with Deterministic Fallback:** Natural-language search, bed recommendations, and occupancy forecasting optionally call Google Gemini or OpenAI-compatible APIs when configured via `.env` (`GEMINI_API_KEY` / `OPENAI_API_KEY`), and automatically fall back to deterministic rule-based parsing, scoring, and math when no key is set or an upstream API error occurs. PostgreSQL policies (gender, maintenance lock, date overlaps) are always enforced authoritatively.
- **Two-Tier Gender Policy:** Buildings support a building-level `gender_policy` (`male`, `female`, or `mixed`), while rooms within a `mixed` building (such as `BLOCK A`) enforce their own room-level `gender_policy`.
- **Mobile QR Scanning on Localhost:** QR codes encode the current portal origin (`window.location.origin`). When testing on `http://localhost:5173`, a separate mobile phone cannot resolve `localhost`—open the frontend via your machine's LAN IP (or set `FRONTEND_BASE_URL` in `.env`) to scan directly from a phone.
- **Single Seeded Building:** Initial seed provisions `BLOCK A (Alpha Residence)` across 5 floors (`0–4`, 35 rooms with amenities, 63 beds); additional buildings can be created by Admin in the UI.
- **Statement Generation Scope:** Monthly rent statements are generated per allocation and billing period (current-month statements are seeded automatically for active/checked-out allocations).
