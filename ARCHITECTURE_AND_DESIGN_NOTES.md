# Architecture & Design Notes — Nectarit Accommodation Management System

This document captures the key architectural choices, concurrency controls, business-rule invariants, API conventions, and DevOps setup behind **Nectarit**.

---

## 1. Architectural Overview

Nectarit uses a three-tier containerized architecture designed for clear separation of concerns and ACID integrity:

1. **Presentation Layer (`frontend/`):** React 19 + TypeScript SPA compiled via Vite and served by Nginx 1.27 (`nginx.conf` proxies `/api/v1/*` to FastAPI). Typed API helpers (`src/api.ts`) align directly with Pydantic schemas.
2. **Application Layer (`backend/app/`):** FastAPI routers under `/api/v1/*` delegate auth/RBAC to FastAPI dependencies (`app/api/dependencies.py`), availability/policy checks to service modules (`app/services/`), and AI capabilities to `app/ai/`.
3. **Persistence Layer (`PostgreSQL 16 + btree_gist`):** Twelve normalized tables managed through SQLAlchemy 2.0 models and Alembic migrations (`d4e5f6a7b8c9` at head).

---

## 2. Core Design Decisions & Trade-Offs

### 2.1 Preventing Double-Bookings Under Race Conditions
- **Why application checks alone aren't enough:** Two managers reserving the same bed or employee within milliseconds would pass a naive `SELECT` check before either `COMMIT`s.
- **Design used:** Multi-step allocation and transfer endpoints lock both the `Employee` and `Bed` rows (`SELECT ... FOR UPDATE` inside `allocations.py`), and PostgreSQL enforces native GiST exclusion constraints (`EXCLUDE USING gist`) on `daterange(start_date, COALESCE(end_date, 'infinity'::date), '[)')` for active/reserved allocations—guaranteeing zero overlapping stays even across concurrent processes.

### 2.2 Hierarchical Gender & Maintenance Policies
- **Two-tier gender enforcement:**
  - `Building.gender_policy` (`male`, `female`, `mixed`) restricts an entire building when set to `male` or `female`.
  - `Room.gender_policy` (`male`, `female`, `mixed`) supports mixed-wing buildings such as `BLOCK A` while enforcing room-level segregation.
- Both [`availability_service.py`](backend/app/services/availability_service.py) and [`allocations.py`](backend/app/api/v1/allocations.py) validate building activation, building gender policy, room gender policy, and `RoomStatus.UNDER_MAINTENANCE` exclusions together.

### 2.3 Single-Admin & Unified Resident Security
- **Database-enforced single Admin:** Partial unique index `uq_users_single_admin` (`ON users (role) WHERE role = 'admin'`) prevents duplicate Admin rows regardless of API caller.
- **Token revocation on deactivation:** Every authenticated request verifies `user.is_active` and current `user.role` against PostgreSQL rather than trusting JWT claims blindly.
- **Unified Resident/Employee flow:** Public `/api/v1/auth/register` always creates a `resident` account linked to an existing `Employee` record, with zero role-selection escalation.

### 2.4 Inclusive-Day Prorated Monthly Finance
- **Formula:** `amount_due = monthly_rent * (charged_days / total_days_in_period)` rounded `ROUND_HALF_UP` to 2 decimal places (`finance.py`).
- Uses actual check-in/check-out dates intersected with the billing window so leap-year February (29 days), partial-month arrivals, and mid-month transfers split charges cleanly without duplicate billing (`uq` on `(allocation_id, billing_period_start, billing_period_end)`).

### 2.5 Hybrid AI Architecture (LLM + Deterministic Fallback)
- **Design principle:** An LLM should never decide bed eligibility, bypass gender rules, or invent capacities.
- **Execution model:**
  1. When `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured in `.env` (`AI_PROVIDER=auto|gemini|openai`), `app/ai/llm_client.py` calls the configured provider via `httpx.post` (with configurable timeout `AI_TIMEOUT_SECONDS`) to parse natural-language filters and generate concise manager summaries.
  2. If no key is configured, `AI_PROVIDER=none`, or an upstream error/timeout occurs, Nectarit automatically executes the deterministic keyword parser (`natural_language_search.py`), explainable scoring engine (`recommendation.py`), and contract/hiring forecast (`occupancy_forecast.py`).
  3. All candidate beds are always filtered and validated by PostgreSQL via `find_available_beds()`.

---

## 3. API & DevOps Conventions

- **Interactive API Docs:** OpenAPI 3 specification served live at `/docs` (Swagger UI) and `/redoc` (ReDoc), with grouped tags and bearer-auth metadata configured in [`backend/app/main.py`](backend/app/main.py).
- **Consistent Errors:** Domain errors return structured HTTP codes (`401`, `403`, `404`, `409`, `422`) with machine-readable `detail.code` + `detail.message` payloads.
- **CI/CD Automation:** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push/PR:
  1. `backend-tests`: PostgreSQL 16 service -> `alembic upgrade head` -> `python -m pytest -q`.
  2. `frontend-lint-and-build`: Node 20 -> `npm ci` -> `npm run lint` (`oxlint`) -> `npm run build` (`tsc -b && vite build`).
  3. `docker-compose-validate`: validates `docker compose config` and builds both production images.
- **Zero Hardcoded Secrets:** `.env` (gitignored) injects DB passwords, JWT secrets, initial seeded credentials (`SEED_ADMIN_*`, `SEED_MANAGER_PASSWORD`, `SEED_RESIDENT_PASSWORD`), and AI API keys.
