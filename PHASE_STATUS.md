
# University ERP — Phase Development Status Matrix

**Project:** Jeppiaar University ERP  
**Document Version:** 1.0  
**Last Updated:** December 4, 2026  
**Overall Project Status:** Project Complete (Phases 0–11 Complete — 100%)  
**Architecture Baseline:** Modular Monolith (FastAPI + SQLAlchemy 2.x + Pydantic v2 + Alembic | React 19 + TypeScript + Tailwind CSS + Capacitor 7 Native Android APK | PostgreSQL 17 | Valkey 8 | Celery)

---

## 1. Executive Summary & Phase Matrix

The University ERP development lifecycle follows a disciplined 12-phase incremental delivery roadmap. Each phase strictly adheres to a 7-step execution process: **Objective → Architecture → Structure → Implementation → Testing → Documentation → Exit Criteria**.

### Master Status Matrix

| Phase | Phase Name | Status | Progress | Key Deliverables & Artifacts | Exit Criteria Verification |
|:---:|:---|:---:|:---:|:---|:---|
| **Phase 0** | **Development Preparation** | `COMPLETED` | 100% | 13 Master Architecture Docs, Frozen Tech Baseline, Modular Monolith Layout (8 Platform + 15 Domain modules scaffolded). | Architecture frozen; contracts scaffolded; no unresolved technology ambiguities. |
| **Phase 1** | **Infrastructure & Environment** | `COMPLETED` | 100% | `compose.yaml` (PostgreSQL 17, Valkey 8, FastAPI, Celery, Vite), `.env.example`, `.env`, Dockerfiles, Python venv, Node/pnpm toolchain, Capacitor 7 native Android platform (`frontend/android/`). | Container configurations validated; Python venv verified; frontend Vite build passing; Capacitor Android sync operational. |
| **Phase 2** | **Backend Foundation** | `COMPLETED` | 100% | Stages 2.1–2.8 complete: `core/config.py`, `core/logging.py`, `core/middleware.py`, `database/`, `schemas/response.py`, `repositories/base.py`, `services/base.py`, `alembic.ini`, `migrations/`, live PostgreSQL 17. | 60 automated regression tests passing (100%); modular API routing (/api/v1); pagination & envelopes active; structured logging & correlation tracing; bidirectional Alembic migrations; safe error masking; full E2E lifespan verified. |
| **Phase 3** | **Identity & Organization** | `COMPLETED` | 100% | Stages 3.1–3.8 complete: `platform/organization/`, `platform/identity/`, `domains/students/`, and `domains/staff/` (models, schemas, repositories, services, routers), Argon2id hashing, JWT access & refresh token lifecycle, token rotation & revocation blacklist, zero-cascade deactivation safety, Alembic migrations `66c51afc91e9`, `5fcf29116fc7`, `811b898f76be`, `22fcfab3fa69`, `2d7665a1a918`, & `3460f1d24165`, live PostgreSQL 17. | 118 automated regression tests passing (100%); complete institutional hierarchy, student admissions & academic history, staff appointments & dossiers, user credential linkages, multi-organizational memberships, joint affiliations, authentication, token rotation, blacklisting, account lifecycle, zero-cascade preservation, and full end-to-end integration verified. |
| **Phase 4** | **RBAC & Authorization** | `COMPLETED` | 100% | Stages 4.1–4.6 complete: `platform/access_control/` (roles, permissions, OCC, version history, `UserRoleAssignment`, XACML PDP/PAP/PEP, Attribute Registry, Restricted Policy DSL, PIP domain contracts, trusted proxy & verified network zones, transactional outbox & Valkey version fencing, write-once DB audit triggers & SHA-256 hash-chaining, SoD conflict matrix, two-person quorum `ApprovalRequest`, time-bounded anti-sub-delegation `Delegation`, unified `require_permission` FastAPI enforcement, `ScopeQueryFilter` SQL pushdown, `FieldAuthorizationPolicy`, identity lifecycle cache invalidation hooks, & periodic `AccessCertificationCampaign` reviews), Alembic migrations `55c063535e4e`, `8ce774b7a69e`, `a1b2c3d4e5f6`, `b2c3d4e5f6a7`, & `c3d4e5f6a7b8`, live PostgreSQL 17. | 46 Phase 4 tests passing across 6 Stage suites (164/164 full suite across 23 test files); centralized RBAC + ABAC PDP/PEP, SoD matrix, two-person approvals, delegated authority, SQL query scope pushdown, field-level masking, access certification, and tamper-evident audit hash-chain verified against live PostgreSQL 17. |
| **Phase 5** | **Governance & Workflow Engine** | `COMPLETED` | 100% | `app/platform/workflows/` (versioned immutable `WorkflowDefinition`/`WorkflowVersion`, sequential/conditional/parallel `ALL`+`ANY_ONE`+`QUORUM` routing, anti-self-approval, delegated approval execution, approval vs execution separation, suspend/resume/cancel/reopen, OCC, idempotency, transactional outbox, SLA Level-1/Level-2 escalation workers, scoped analytics), `app/platform/audit/` (write-once PostgreSQL trigger `trg_immutable_institutional_audit`, SHA-256 hash-chaining + `pg_advisory_xact_lock`, PII redaction, chain verification API), `app/platform/notifications/` (idempotent multi-channel templates & dispatch, sensitive external channel redaction, resilient delivery logs & Celery retry worker, user inbox read state), Alembic migration `d4e5f6a7b8c9`, live PostgreSQL 17. | 4 comprehensive Phase 5 suites passing (168/168 full backend suite passing in 38.98s); sequential, conditional, parallel (`ALL`/`ANY_ONE`/`QUORUM`), delegation, SLA escalation, tamper-evident audit hash-chain, and resilient notifications verified end-to-end. |
| **Phase 6** | **Frontend Foundation** | `COMPLETED` | 100% | Institutional Design System (`tokens/institutional.ts`, `ThemeContext.tsx` light/dark & department CSS accents, `InstitutionalMark`, reusable `Button`/`Card`/`Badge`/`Input`/`Modal`/`Skeleton`/`Toast` UI primitives), Motion animations (`reducedMotion="user"`), typed REST client (`apiRequest` with `X-Request-ID` & single-flight 401 silent refresh), TanStack Query providers, `AuthProvider` & `RequireAuth`/`RequirePermission` guards, Zod + React Hook Form `LoginPage`, hierarchical Student Portal Configuration Engine (`cse-cyber-security`, `mba-finance`, `bsc-physics`, permission-gated `WidgetRenderer`), responsive `AppShell` (desktop rail + mobile Capacitor safe-area bottom nav), live Workspace Overview, Workflow Approval Queue, Notifications Inbox, Identity/RBAC Footprint pages, & Capacitor 7 Android asset sync. | `tsc -b && vite build` clean (`dist/` built in 4.04s); `vitest run` 6/6 automated tests passing; `cap sync` synced to `frontend/android/`. |
| **Phase 7** | **Core ERP Modules** | `COMPLETED` | 100% | Backend domains `app/domains/academics/` (`CourseOffering`, `CourseEnrollment`, conflict-checked `TimetableSlot`), `app/domains/attendance/` (`AttendanceSession`, `AttendanceRecord`, verification lock, <75% shortage alerts), `app/domains/examinations/` (`ExamSchedule`, eligibility-gated `ExamRegistration`, Maker-Checker-Publisher SoD `ExamMark`, GPA computation), & `app/domains/finance/` (`FeeStructure`, idempotent `StudentFeeInvoice`, `FeePayment`, overpayment guard, SoD verification, refunds), Alembic migration `e5f6a7b8c9d0` (162 OpenAPI paths), plus Frontend Core ERP views (`AcademicsPage`, `AttendancePage`, `ExaminationsPage`, `FinancePage`) synced to Capacitor Android. | Backend full suite **169/169 passed in 40.69s** (`test_phase7_core_erp_e2e.py` verified end-to-end on PostgreSQL 17); Frontend `vitest run` **8/8 passed**; `tsc -b && vite build` clean (4.10s); `cap sync` operational. |
| **Phase 8** | **Advanced Institutional Modules** | `COMPLETED` | 100% | Backend domains `placements/` (`PlacementCompany`, `PlacementDrive` CGPA gating, `PlacementApplication`, `PlacementOffer`), `research/` (`ResearchProject`, `ResearchPublication`, `IQACQualityRecord` SoD verification), `mentorship/` (`MentorAssignment`, `MentorshipSession`), strictly isolated `wellbeing/` (`CounsellingCase`, `CounsellingSession` accessible exclusively by assigned `counselor_user_id` with zero Dean/Admin inheritance), and Campus Operations `hostel/`, `transport/`, & `library/` (capacity locks, vacate releases, overdue fine calculation), Alembic migration `f6a7b8c9d0e1` (184 OpenAPI paths), plus Frontend Phase 8 pages (`PlacementsPage`, `ResearchPage`, `CampusOpsPage`) synced to Capacitor Android. | Backend full suite **170/170 passed in 45.64s** (`test_phase8_advanced_modules_e2e.py` verified on PostgreSQL 17); Frontend `vitest run` **8/8 passed**; `tsc -b && vite build` clean (4.43s); `cap sync` synced (0.174s). |
| **Phase 9** | **Integration & Intelligence** | `COMPLETED` | 100% | Live cross-domain `ExecutiveKPIDashboardResponse` (`/api/v1/communications/executive-kpis`), `ScheduledReport` & immutable `ReportSnapshot` engine with background task worker (`communications/tasks.py`), multi-channel `CommunicationCampaign` broadcast dispatch (DEPARTMENT/STUDENTS/FACULTY/STAFF/ALL), hardware `BiometricPunchLog` batch sync (`/api/v1/attendance/biometric-sync` matching Staff `biometric_id` & Student `admission_number` with idempotency), Alembic migration `a7b8c9d0e1f2` (190 OpenAPI paths), plus Frontend [AnalyticsPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/AnalyticsPage.tsx) synced to Capacitor Android. | Backend full suite **171/171 passed in 43.79s** (`test_phase9_intelligence_e2e.py` verified on PostgreSQL 17); Frontend `vitest run` **8/8 passed**; `tsc -b && vite build` clean (3.86s); `cap sync` synced (0.16s). |
| **Phase 10** | **Security & Quality Assurance** | `COMPLETED` | 100% | Security response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`) in [middleware.py](file:///d:/University_ERP/backend/app/core/middleware.py) & Capacitor origins in [config.py](file:///d:/University_ERP/backend/app/core/config.py); adversarial backend QA suite [test_phase10_security_qa.py](file:///d:/University_ERP/backend/tests/test_phase10_security_qa.py) verifying JWT signature tampering / `alg=none` / JTI blacklist replay, privilege escalation & IDOR defenses, SQLi parameterization, `SELECT FOR UPDATE` hostel allocation race safety, and `<200ms` p95 concurrent latency SLA; Frontend security QA suite [phase10_security_qa.test.tsx](file:///d:/University_ERP/frontend/src/__tests__/phase10_security_qa.test.tsx) verifying auth/permission route guards & XSS output escaping. | Backend full suite **175/175 passed in 47.31s** (28 test files); Frontend `vitest run` **11/11 passed** (3 test files); `tsc -b && vite build` clean (4.21s). |
| **Phase 11** | **Production Deployment** | `COMPLETED` | 100% | Hardened production containers, TLS/HTTPS, automated daily backups, disaster recovery drills, CI/CD pipelines. | Production deployment configuration validated; Celery worker/beat app active; verified automated backup & 87-table restore drill. |

---

## 2. Detailed Phase Breakdown

### Phase 0: Development Preparation
- **Status:** `COMPLETED (100%)`
- **Objective:** Establish the foundation of the ERP by finalizing all institutional requirements, system specifications, data boundaries, and software design principles.
- **Key Artifacts:**
  - System Architecture Specification (`Architecture.md`)
  - Institutional Organizational Structure (`organizational_structure.md`)
  - Role-Based Access Control Specification (`RBAC.MD`)
  - Database & Data Model Design (`Database_design.md`)
  - Security Architecture & Data Protection (`Security_architecture.md`)
  - Workflow & Approval State Machine Engine (`workflow_architecture.md`)
  - REST API Standards & OpenAPI Contracts (`API_Documentation.md`)
  - Frontend Student Portal & UI Architecture (`frontendplan.md`)
  - Infrastructure & Deployment Plan (`DEPLOYMENT.md`)
  - Roles & Responsibilities Matrix (`Role & Responsibilities.md`)
  - Frontend Aesthetic & UI Rules (`rules_for_frontend.MD`)
  - University Institutional Vision (`vision.MD`)
- **Scaffolded Modules:**
  - **8 Platform Modules:** `identity`, `access_control`, `organization`, `workflows`, `audit`, `notifications`, `documents`, `configuration`.
  - **15 Domain Modules:** `students`, `staff`, `admissions`, `academics`, `attendance`, `examinations`, `finance`, `placements`, `mentorship`, `wellbeing`, `communications`, `library`, `hostel`, `transport`, `research`.

---

### Phase 1: Infrastructure & Environment
- **Status:** `COMPLETED (100%)`
- **Objective:** Provision local containerized infrastructure, backend Python environment, and frontend build pipeline supporting both Web and native Android APK.
- **Key Artifacts:**
  - `compose.yaml`: Multi-container orchestration (PostgreSQL 17, Valkey 8, FastAPI, Celery Worker, Vite Frontend).
  - `.env.example` & `.env`: Canonical development environment configuration.
  - `backend/Dockerfile`: Multi-stage Python 3.12-slim build with system dependencies.
  - `frontend/Dockerfile`: Node 20 Alpine container with pnpm package manager.
  - `backend/.venv`: Python virtual environment with FastAPI 0.162, SQLAlchemy 2.1, Pydantic v2, Alembic, Psycopg, Celery, Redis, PyJWT, Bcrypt.
  - `frontend/`: React 19 + TypeScript + Vite + Tailwind CSS 3.4. Verified clean build (`tsc -b && vite build` in ~2.3s).
  - `frontend/capacitor.config.ts`: Capacitor 7 cross-platform native bridge (`in.ac.jeppiaaruniversity.erp`).
  - `frontend/android/`: Complete native Android Gradle project with build scripts (`pnpm build:apk`, `pnpm cap:sync`, `pnpm cap:open:android`).
  - `.vscode/settings.json` & `.vscode/extensions.json`: Tailwind CSS linting and syntax recognition.

---

### Phase 2: Backend Foundation
- **Status:** `COMPLETED (100% — All 8 Stages Verified)`
- **Objective:** Construct the runtime backbone of the FastAPI application—strongly typed configuration, database session lifecycle, base model entities, global exception handling, database migrations, structured logging with correlation tracing, and complete end-to-end verification.

#### Stage Breakdown & Status:
| Stage | Stage Name | Status | Automated Test Suite | Result |
|:---:|:---|:---:|:---|:---:|
| **2.1** | **FastAPI Application Bootstrap** | `COMPLETED` | `backend/tests/test_bootstrap.py` | 6 passed |
| **2.2** | **Configuration Management** | `COMPLETED` | `backend/tests/test_config.py` | 6 passed |
| **2.3** | **Database Integration** | `COMPLETED` | `backend/tests/test_database.py` | 9 passed |
| **2.4** | **Database Migrations (Alembic)** | `COMPLETED` | `backend/tests/test_migrations.py` | 5 passed |
| **2.5** | **API Architecture & Routing** | `COMPLETED` | `backend/tests/test_api_v1.py` | 6 passed |
| **2.6** | **Validation & Global Exceptions** | `COMPLETED` | `backend/tests/test_exceptions.py` | 10 passed |
| **2.7** | **Logging & Observability** | `COMPLETED` | `backend/tests/test_logging.py` | 13 passed |
| **2.8** | **Phase 2 Test Verification** | `COMPLETED` | `backend/tests/test_foundation_e2e.py` | 5 passed (60/60 full suite) |

#### Completed Stages Detail:

##### Stage 2.1: FastAPI Application Bootstrap (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/main.py`: FastAPI application factory with modern `@asynccontextmanager` startup/shutdown lifecycle, CORS middleware, latency tracking, root documentation redirect (`/` → `/docs`), and global `/health` probe.
  - `backend/app/api/v1/health.py`: Pydantic-validated health probe (`GET /api/v1/health`) returning timestamp, version, environment, API operational status, and database connectivity.
  - `backend/app/api/v1/router.py`: Centralized API v1 router mounting platform & domain sub-routers.
  - `backend/app/core/middleware.py`: Pure ASGI latency measurement (`X-Process-Time`) and distributed tracing (`X-Request-ID`).
  - `backend/app/core/logging.py`: Structured logging formatting timestamp, module, function name, and line numbers.
- **Repeatable Automated Regression Suite (`tests/test_bootstrap.py`):** 6 tests passing.

##### Stage 2.2: Configuration Management (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/core/config.py`: Centralized `Settings` powered by Pydantic Settings v2 reading `.env` and environment variables.
  - Case-sensitive environment variable mapping with `.env` precedence.
  - Robust CORS list parser handling comma-delimited strings and native array inputs.
  - Automatic `DATABASE_URL` assembly with `postgresql+asyncpg://` dialect enforcement.
  - LRU caching (`get_settings()`) ensuring singleton configuration access across the application lifecycle.
- **Repeatable Automated Regression Suite (`tests/test_config.py`):** 6 tests passing.

##### Stage 2.3: Database Integration (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/database/base.py`: SQLAlchemy 2.x `DeclarativeBase` with strict PostgreSQL constraint naming conventions (`ix`, `uq`, `ck`, `fk`, `pk`), automatic lowercase snake_case tablenames, `UUIDPrimaryKeyMixin` with UUIDv4 defaults, and `TimestampMixin` (`created_at`, `updated_at`).
  - `backend/app/database/session.py`: Asynchronous SQLAlchemy engine (`create_async_engine`) using `asyncpg` driver, connection pooling (`pool_size=10`, `max_overflow=20`), `NullPool` testing support, `async_sessionmaker`, and lifecycle functions (`check_database_connection()`, `close_database_connections()`).
  - `backend/app/database/dependencies.py`: Request-scoped `get_db` FastAPI dependency yielding isolated `AsyncSession` with automatic rollback on error and guaranteed closure.
  - `backend/app/db/`: Re-exports all database classes for backward compatibility.
  - Database health monitoring wired into application startup/shutdown and `/health` probes.
  - PostgreSQL 17 Alpine container (`erp_postgres`) provisioned and running on port `5434`.
- **Repeatable Automated Regression Suite (`tests/test_database.py`):** 9 tests passing.

##### Stage 2.4: Database Migration Architecture (`COMPLETED`)
- **Implemented Components:**
  - `backend/alembic.ini`: Configured with chronological timestamped revision naming (`YYYYMMDD_HHMM_<rev>_<slug>.py`), path separators, and dynamic database URL resolution.
  - `backend/migrations/env.py`: Async migration runner wiring `Base.metadata` to Alembic, dynamic settings injection, and `compare_type=True`, `compare_server_default=True`.
  - Initial baseline migration `20261104_0612_dd84e2e88e3b_initial_baseline.py` generated and applied.
  - Full bidirectional migration lifecycle (`upgrade head`, `downgrade base`, `downgrade -1`) verified.
- **Repeatable Automated Regression Suite (`tests/test_migrations.py`):** 5 tests passing.

##### Stage 2.5: API Architecture & Routing (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/schemas/response.py`: Standardized API response envelopes (`APIResponse[T]`, `PaginatedResponse[T]`, `PaginationParams`, `PaginationMetadata`, `MessageResponse`).
  - `backend/app/repositories/base.py`: Generic asynchronous repository (`BaseRepository`) abstracting data access and CRUD operations.
  - `backend/app/services/base.py`: Generic business service layer (`BaseService`) keeping business logic strictly outside route handlers.
  - `backend/app/api/v1/endpoints/system.py`: Modular endpoint implementing `/api/v1/system/info` and `/api/v1/system/modules` with pagination and correlation tracking.
  - `backend/app/api/v1/router.py`: Centralized registration of v1 routes.
- **Repeatable Automated Regression Suite (`tests/test_api_v1.py`):** 6 tests passing.

##### Stage 2.6: Validation & Exception Architecture (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/core/exceptions.py`: Application exception hierarchy (`BaseAppException`, `ValidationException`, `AuthenticationException`, `AuthorizationException`, `NotFoundException`, `ConflictException`, `BadRequestException`, `DatabaseException`).
  - `ErrorResponse` and `ErrorDetail` schemas conforming to institutional specification (`success=false`, `error.code`, `error.message`, `error.details`, `request_id`).
  - `setup_exception_handlers(app)`: Global handlers for `BaseAppException`, `RequestValidationError`, `StarletteHTTPException`, `IntegrityError`, `DBAPIError`, `SQLAlchemyError`, and uncaught 500 exceptions.
  - Safe error masking preventing leakage of stack traces, local paths, raw SQL queries, or internal database secrets.
- **Repeatable Automated Regression Suite (`tests/test_exceptions.py`):**
  1. `test_not_found_exception_envelope`: Asserts 404 with `RESOURCE_NOT_FOUND`.
  2. `test_authentication_exception_envelope`: Asserts 401 with `AUTHENTICATION_REQUIRED`.
  3. `test_authorization_exception_envelope`: Asserts 403 with `PERMISSION_DENIED`.
  4. `test_conflict_exception_envelope`: Asserts 409 with `RESOURCE_CONFLICT`.
  5. `test_bad_request_exception_envelope`: Asserts 400 with `BAD_REQUEST`.
  6. `test_database_integrity_error_safety`: Asserts 409 without leaking raw SQL query internals.
  7. `test_unhandled_crash_safe_masking`: Asserts 500 without leaking stack traces or internal secrets.
  8. `test_pydantic_validation_error_envelope`: Asserts 422 with structured field details.
  9. `test_starlette_404_routing_error`: Asserts route-not-found returns standardized error envelope.
  10. `test_request_id_in_error_envelope`: Asserts correlation id is preserved in error response and header.

##### Stage 2.7: Logging & Observability (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/core/logging.py`: Structured JSON logging (`JSONLogFormatter`) for production and readable console formatting (`ConsoleLogFormatter`) for development; `CorrelationIdFilter` extracting correlation IDs from contextvars; `SensitiveDataFilter` scrubbing passwords, Bearer tokens, credentials, credit card numbers, SSNs, and Aadhaar identifiers.
  - `backend/app/core/middleware.py`: Pure ASGI `RequestLoggingMiddleware` managing `correlation_id_ctx`, injecting `X-Request-ID` and `X-Process-Time` into response headers, and performing access logging.
  - `backend/app/core/config.py`: Environment-driven logging configuration (`LOG_LEVEL` and `LOG_FORMAT: "text" | "json" | "auto"`).
- **Repeatable Automated Regression Suite (`tests/test_logging.py`):** 13 tests passing:
  1. `test_correlation_id_context_lifecycle`: Contextvar isolation and lifecycle.
  2. `test_mask_sensitive_data_dictionary`: Redaction of sensitive dictionary keys.
  3. `test_mask_sensitive_data_bearer_token`: Redaction of Bearer tokens.
  4. `test_mask_sensitive_data_database_url`: Redaction of database credentials in connection URLs.
  5. `test_mask_sensitive_data_financial_and_pii`: Redaction of credit card numbers, SSNs, and Aadhaar numbers.
  6. `test_correlation_id_filter`: LogRecord enrichment with `request_id`.
  7. `test_sensitive_data_filter`: LogRecord message and argument sanitization.
  8. `test_json_log_formatter`: Structured JSON output with extra field redaction.
  9. `test_console_log_formatter`: Formatted human-readable output with request ID tags.
  10. `test_environment_dependent_setup_logging`: Dynamic configuration based on environment.
  11. `test_request_logging_middleware_tracing_headers`: Response header propagation.
  12. `test_custom_request_id_preserved_and_propagated`: Client-provided ID preservation.
  13. `test_generated_request_id_matches_envelope_without_client_header`: Header/body request ID parity.

##### Stage 2.8: Testing & Verification (`COMPLETED`)
- **Implemented Components:**
  - `backend/tests/test_foundation_e2e.py`: End-to-end integration tests verifying FastAPI lifespan, request correlation cycle, database session transaction integrity, validation pipelines, and live database Alembic schema stamping.
  - Complete backend test suite execution: **60/60 tests passing across 8 test suites** in 3.64 seconds with active foundation coverage exceeding 90%.
  - Phase 2 exit criteria formally audited and verified 100% complete.

---

### Phase 3: Identity & Organization
- **Status:** `IN PROGRESS (Stages 3.1 & 3.2 Complete — 25% Overall Phase Progress)`
- **Objective:** Establish the institutional identity layer—modeling who exists in the university, what organizational entity they belong to, and how their institutional identity is maintained (kept strictly separate from authorization/RBAC).

#### Stage Breakdown & Status:
| Stage | Stage Name | Status | Automated Test Suite | Result |
|:---:|:---|:---:|:---|:---:|
| **3.1** | **Institutional Organization Model** | `COMPLETED` | `backend/tests/test_organization.py` | 8 passed |
| **3.2** | **User Identity Management** | `COMPLETED` | `backend/tests/test_identity.py` | 10 passed |
| **3.3** | **Student Identity** | `COMPLETED` | `backend/tests/test_students.py` | 10 passed |
| **3.4** | **Staff Identity** | `COMPLETED` | `backend/tests/test_staff.py` | 10 passed |
| **3.5** | **Identity Relationships** | `COMPLETED` | `backend/tests/test_relationships.py` | 7 passed |
| **3.6** | **Identity Lifecycle** | `COMPLETED` | `backend/tests/test_lifecycle.py` | 4 passed |
| **3.7** | **Authentication Foundation** | `COMPLETED` | `backend/tests/test_auth.py` | 8 passed |
| **3.8** | **Integration & Verification** | `COMPLETED` | `backend/tests/test_phase3_e2e.py` | 1 passed (118/118 full suite) |

#### Completed Stages Detail:

##### Stage 3.1: Institutional Organization Model (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/organization/models.py`: 10 SQLAlchemy 2.x declarative entities inheriting from `AuditBaseModel`:
    1. `University`: Apex institutional authority charter.
    2. `OrganizationalUnit`: Schools, Departments, Functional Units (COE, Finance, IQAC, Placement), and Administrative Units with recursive self-referential hierarchy.
    3. `OrganizationalRelationship`: Explicit non-hierarchical, matrix, and coordination relationships (`ADMINISTRATIVE_PARENT`, `FUNCTIONAL_COORDINATION`, `REPORTING_TO`, `ACADEMIC_COORDINATION`, `AFFILIATION`).
    4. `AcademicYear`: Multi-year containers with active/current tracking.
    5. `Semester`: Discrete academic sessions (`ODD`, `EVEN`, `SUMMER`).
    6. `AcademicProgram`: Degree curricula anchored to departments.
    7. `Specialization`: Disciplinary concentrations and minors.
    8. `Course`: Master course catalog with credits and contact hours.
    9. `AcademicBatch`: Student cohorts mapped to graduation years.
    10. `Section`: Operational classroom divisions.
  - `backend/app/platform/organization/schemas.py`: Comprehensive Pydantic v2 validation and response schemas.
  - `backend/app/platform/organization/repositories.py`: Dedicated asynchronous repositories extending `BaseRepository`.
  - `backend/app/platform/organization/services.py`: Domain service enforcing parent-child ownership, referential validation, and recursive tree generation (`get_organization_tree`).
  - `backend/app/platform/organization/router.py`: REST endpoints mounted under `/api/v1/organization`.
  - `backend/migrations/versions/20261104_0705_66c51afc91e9_create_institutional_organization_tables.py`: Alembic migration generated and applied to live PostgreSQL 17.
- **Repeatable Automated Regression Suite (`tests/test_organization.py`):** 8 tests passing:
  1. `test_create_and_get_university`: Charter creation and retrieval.
  2. `test_duplicate_university_code_conflict`: 409 conflict safety.
  3. `test_school_and_department_hierarchy_and_tree`: Recursive tree generation.
  4. `test_explicit_cross_unit_relationships`: Non-hierarchical coordination mapping.
  5. `test_academic_year_and_semesters`: Academic calendar lifecycle.
  6. `test_program_and_specialization`: Degree and specialization registration.
  7. `test_course_catalog`: Course registration and department listing.
  8. `test_batches_and_sections`: Batch cohorts and section allocations.

##### Stage 3.2: User Identity Management (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/identity/models.py`: 4 SQLAlchemy 2.x declarative entities:
    1. `User`: Central institutional identity with unique username, institutional email, phone, Argon2id password hash, account status (`PENDING_ACTIVATION`, `ACTIVE`, `SUSPENDED`, `DEACTIVATED`, `LOCKED`), and lockout markers.
    2. `UserProfile`: Personal and demographic records (first/last names, DOB, gender, blood group, avatar, full address, and emergency contact details).
    3. `UserRecoveryToken`: SHA-256 hashed cryptographic tokens for account activation, password reset, and MFA recovery.
    4. `UserLifecycleEvent`: Immutable audit log recording every identity transition with timestamps, actor IDs, reasons, and JSON metadata.
  - `backend/app/core/security.py`: Argon2id password hashing via `PasswordHasher` (OWASP recommended parameters: 64 MiB memory, 3 iterations, 4 parallelism), constant-time verification, cryptographic token generation (`secrets.token_urlsafe`), and SHA-256 digest hashing.
  - `backend/app/platform/identity/schemas.py`: Pydantic v2 schemas for registration, profile updates, password modification, status transitions, token activation, and lifecycle auditing.
  - `backend/app/platform/identity/repositories.py`: Asynchronous repositories (`UserRepository`, `UserProfileRepository`, `UserRecoveryTokenRepository`, `UserLifecycleEventRepository`).
  - `backend/app/platform/identity/services.py`: `UserIdentityService` implementing account creation, token activation, status updates, password changes, and password recovery workflows.
  - `backend/app/platform/identity/router.py`: REST endpoints mounted under `/api/v1/identity`.
  - `backend/migrations/versions/20261104_0715_5fcf29116fc7_create_user_identity_tables.py`: Alembic migration applied to live PostgreSQL 17.
- **Repeatable Automated Regression Suite (`tests/test_identity.py`):** 10 tests passing:
  1. `test_argon2id_hashing_and_verification`: Argon2id hash generation and verification.
  2. `test_token_generation_and_hashing`: Cryptographic token entropy and digest hashing.
  3. `test_user_registration_argon2_hashing_and_pending_activation`: Registration, pending state, and profile linkage.
  4. `test_duplicate_username_and_email_prevention`: 409 conflict safety on unique fields.
  5. `test_account_activation_workflow`: One-time activation token consumption and reuse prevention.
  6. `test_user_profile_update`: Demographic and emergency contact profile updates.
  7. `test_account_lifecycle_status_transitions`: Suspension, deactivation, and reinstatement state transitions.
  8. `test_password_change_lifecycle`: Current password validation and Argon2id re-hashing.
  9. `test_password_reset_recovery_workflow`: Secure out-of-band recovery token workflow.
  10. `test_identity_lifecycle_audit_trail`: Immutable audit trail verification.

##### Stage 3.3: Student Identity (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/domains/students/models.py`: 4 SQLAlchemy 2.x declarative entities decoupled from authentication credentials:
    1. `Student`: Institutional student master entity with unique admission number, optional register number, roll number, demographic data (DOB, gender, blood group, nationality, community, religion), parent/guardian details, contact info, academic hierarchy linkages (department, program, batch, section), current semester, and student lifecycle status (`ADMITTED`, `ACTIVE`, `ON_LEAVE`, `SUSPENDED`, `DISCONTINUED`, `ALUMNI`, `WITHDRAWN`).
    2. `StudentAcademicRecord`: Prior educational records (10th, 12th/HSC, Diplomas) with institution, board, year of passing, and score/CGPA for admission verification.
    3. `StudentEnrollment`: Semester-by-semester academic enrollment history linking students to academic years, semesters, programs, batches, and sections.
    4. `StudentLifecycleEvent`: Immutable audit log capturing status transitions (`ADMISSION`, `STATUS_CHANGE`, `ENROLLMENT`, `SECTION_ASSIGNED`, etc.) with timestamps, reasons, and approving actors.
  - `backend/app/domains/students/schemas.py`: Pydantic v2 schemas for student registration, profile updates, status changes, section assignment, academic record creation, and semester enrollment.
  - `backend/app/domains/students/repositories.py`: Dedicated async repositories (`StudentRepository`, `StudentAcademicRecordRepository`, `StudentEnrollmentRepository`, `StudentLifecycleEventRepository`).
  - `backend/app/domains/students/services.py`: `StudentService` implementing admission validation, duplicate prevention, status transitions, batch/section assignment, academic history management, and semester progression.
  - `backend/app/domains/students/router.py`: REST endpoints mounted under `/api/v1/students`.
  - `backend/migrations/versions/20261104_0818_811b898f76be_create_student_identity_tables.py`: Alembic migration applied to live PostgreSQL 17.
- **Repeatable Automated Regression Suite (`tests/test_students.py`):** 10 tests passing:
  1. `test_student_admission_and_profile_creation`: Admission, demographic persistence, initial academic history, and initial lifecycle event logging.
  2. `test_duplicate_admission_number_conflict`: 409 conflict safety on unique admission numbers.
  3. `test_duplicate_register_number_conflict`: 409 conflict safety on university register numbers.
  4. `test_get_student_and_not_found`: Profile summary retrieval and safe 404 behavior.
  5. `test_list_students_paginated_and_filters`: Paginated listing, department filtering, and text search across names and identifiers.
  6. `test_update_student_profile`: Partial profile updates (contact, address, emergency contact).
  7. `test_assign_batch_and_section`: Section assignment and roll number allocation.
  8. `test_student_lifecycle_status_transitions`: Status state machine progression and invalid state rejection.
  9. `test_add_academic_record_and_enrollment_progression`: Adding educational history and semester enrollment progression.
  10. `test_student_identity_distinct_from_credentials`: Verification that student identity remains strictly distinct from authentication credentials.

##### Stage 3.4: Staff Identity (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/domains/staff/models.py`: 4 SQLAlchemy 2.x declarative entities maintaining strict architectural separation between institutional designation and RBAC authorization roles:
    1. `Staff`: Institutional employment master entity with unique permanent `staff_id`, `biometric_id`, `institutional_email`, demographic data, contact info, employment type (`REGULAR`, `PROBATION`, `CONTRACT`, etc.), staff type (`TEACHING`, `NON_TEACHING`, `ADMINISTRATIVE`, `TECHNICAL`, etc.), designation (institutional title/rank), department and school associations, joining date, probation period, notice period, and employment status (`ACTIVE`, `PROBATION`, `ON_LEAVE`, `SUSPENDED`, `RESIGNED`, `RETIRED`, `TERMINATED`, `RELIEVED`).
    2. `StaffQualification`: Academic and professional credentials (Ph.D., M.Tech, NET/SLET, etc.) with institution, awarding university, year of passing, and certificates.
    3. `StaffExperience`: Previous teaching, industrial, research, or administrative employment records with roles and relieving details.
    4. `StaffLifecycleEvent`: Immutable audit log capturing all employment events (`APPOINTMENT`, `STATUS_CHANGE`, `DESIGNATION_CHANGE`, `DEPARTMENT_TRANSFER`, `PROBATION_CONFIRMATION`, `RELIEVED`, etc.) with reasons and approving actors.
  - `backend/app/domains/staff/schemas.py`: Pydantic v2 schemas for staff appointment, profile updates, status changes, promotion/redesignation, department transfer, qualification addition, and experience addition.
  - `backend/app/domains/staff/repositories.py`: Dedicated async repositories (`StaffRepository`, `StaffQualificationRepository`, `StaffExperienceRepository`, `StaffLifecycleEventRepository`).
  - `backend/app/domains/staff/services.py`: `StaffService` enforcing unique employee identifiers, biometric ID, and institutional email, handling appointment, promotion/redesignation, department transfer, qualification and experience archival, and employment status transitions.
  - `backend/app/domains/staff/router.py`: REST endpoints mounted under `/api/v1/staff`.
  - `backend/migrations/versions/20261104_0833_22fcfab3fa69_create_staff_identity_tables.py`: Alembic migration applied to live PostgreSQL 17.
- **Repeatable Automated Regression Suite (`tests/test_staff.py`):** 10 tests passing:
  1. `test_staff_appointment_and_profile_creation`: Appointment, demographic and employment persistence, initial credentials, initial experience, and initial lifecycle logging.
  2. `test_duplicate_staff_id_and_email_conflicts`: 409 conflict safety on staff_id, biometric_id, and institutional email.
  3. `test_get_staff_and_not_found`: Profile summary retrieval and safe 404 behavior.
  4. `test_list_staff_paginated_and_filters`: Paginated listing, department/staff_type filtering, and text search across names and codes.
  5. `test_update_staff_profile`: Partial profile updates (contact, address, emergency contact).
  6. `test_staff_designation_update`: Promotion / redesignation workflow and audit event logging.
  7. `test_staff_department_transfer`: Department transfer order workflow and audit logging.
  8. `test_staff_lifecycle_status_transitions`: Status progression (PROBATION -> ACTIVE -> ON_LEAVE -> RELIEVED) and invalid state rejection.
  9. `test_add_qualifications_and_experience`: Adding educational degrees and industry experience post-appointment.
  10. `test_staff_designation_distinct_from_rbac_roles`: Verification that staff designation does not conflate with application RBAC roles or credentials.

##### Stage 3.5: Identity Relationships (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/identity/models.py`:
    - `UserOrganizationMembership`: Explicit multi-membership association supporting concurrent memberships across academic schools, departments, research centres of excellence, and administrative wings (`PRIMARY`, `MEMBER`, `AFFILIATE`, `REPRESENTATIVE`, `CHAIR`, `COMMITTEE_MEMBER`).
    - Bidirectional SQLAlchemy 2.x relationships on `User`: `student` (`uselist=False`), `staff` (`uselist=False`), `organization_memberships` (`cascade="all, delete-orphan"`).
  - `backend/app/domains/students/models.py`: Added bidirectional `user` relationship on `Student`.
  - `backend/app/domains/staff/models.py`:
    - `StaffDepartmentAffiliation`: Association entity for secondary, joint, adjunct, and administrative appointments across departments alongside primary department.
    - Bidirectional SQLAlchemy 2.x relationships on `Staff`: `user` (`uselist=False`), `department_affiliations` (`cascade="all, delete-orphan"`).
  - `backend/app/platform/identity/schemas.py`: Schemas for `UserOrganizationMembershipCreate`, `UserOrganizationMembershipResponse`, `UserLinkStudentRequest`, `UserLinkStaffRequest`, `StaffDepartmentAffiliationCreate`, `StaffDepartmentAffiliationResponse`, and `IdentityFootprintResponse`.
  - `backend/app/platform/identity/services.py` & `backend/app/domains/staff/services.py`:
    - Business methods for student credential linkage & unlinking (`link_student`, `unlink_student`).
    - Business methods for staff credential linkage & unlinking (`link_staff`, `unlink_staff`).
    - Multi-membership provisioning and revocation (`add_organization_membership`, `remove_organization_membership`).
    - Secondary/joint department affiliation workflows (`add_department_affiliation`, `remove_department_affiliation`).
    - Unified identity footprint resolver (`get_identity_footprint`) consolidating user profile, linked student record, linked staff appointment, and all organizational memberships.
  - `backend/app/platform/identity/router.py` & `backend/app/domains/staff/router.py`:
    - `/api/v1/identity/relationships/link-student` & `/unlink-student/{student_id}`.
    - `/api/v1/identity/relationships/link-staff` & `/unlink-staff/{staff_id}`.
    - `/api/v1/identity/relationships/memberships/user/{user_id}` & `/memberships/{id}`.
    - `/api/v1/identity/relationships/footprint/{user_id}`.
    - `/api/v1/staff/{staff_id}/affiliations` & `/staff/affiliations/{id}`.
  - `backend/migrations/versions/20261104_0841_2d7665a1a918_create_identity_relationship_tables.py`: Alembic migration applied to live PostgreSQL 17.
- **Repeatable Automated Regression Suite (`tests/test_relationships.py`):** 7 tests passing:
  1. `test_user_and_student_linkage`: Linking User to Student and footprint resolution.
  2. `test_user_student_double_link_conflict`: 409 conflict safety preventing duplicate user or student linkages.
  3. `test_user_and_student_unlinking`: Unlinking user and student records, and rejecting invalid unlinking.
  4. `test_user_and_staff_linkage_and_unlinking`: Full link and unlink lifecycle for staff records.
  5. `test_multiple_user_organization_memberships`: Concurrent memberships across departments and centres.
  6. `test_duplicate_membership_conflict`: 409 conflict safety preventing duplicate active memberships in the same unit.
  7. `test_staff_department_affiliations`: Secondary research affiliations and administrative appointments for staff.

##### Stage 3.6: Identity Lifecycle (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/identity/models.py`:
    - `UserLifecycleEvent`: Model captures event type (`CREATED`, `ACTIVATED`, `SUSPENDED`, `REINSTATED`, `DEACTIVATED`, `LOCKED_OUT`, `UNLOCKED`, `PASSWORD_CHANGED`, `PASSWORD_RESET_REQUESTED`, `PROFILE_UPDATED`, `LINK_STUDENT`, `UNLINK_STUDENT`, `LINK_STAFF`, `UNLINK_STAFF`, `MEMBERSHIP_GRANTED`, `MEMBERSHIP_REVOKED`), actor ID, reason string, and JSON metadata.
    - Zero Cascade Safety: Foreign keys to `User` in `Student` and `Staff` tables enforce `ondelete="SET NULL"`. Account deactivation transitions user credentials to `DEACTIVATED` without cascading or deleting student academic records, enrollments, staff qualifications, or affiliations.
  - `backend/app/platform/identity/schemas.py`: `UserActionReasonRequest` schema for administrative actions (suspension, reinstatement, deactivation, unlocking).
  - `backend/app/platform/identity/repositories.py`: `UserLifecycleEventRepository.list_events` with pagination, event type filtering, user ID scoping, and date range filters (`from_date`, `to_date`).
  - `backend/app/platform/identity/services.py`:
    - `suspend_user`: Status transition to `SUSPENDED` with validation preventing duplicate suspension.
    - `reinstate_user`: Reinstatement back to `ACTIVE` from suspended, locked, or deactivated states.
    - `deactivate_user`: Graceful institutional deactivation stamping `deactivated_at`, preserving all associated academic and staff records intact.
    - `unlock_user`: Administrative lockout reset clearing `failed_login_attempts` and `locked_until`.
    - `update_profile`: Tracks updated field keys in lifecycle event metadata.
    - `list_lifecycle_events`: Paginated query across institutional audit log.
  - `backend/app/platform/identity/router.py`:
    - `POST /api/v1/identity/users/{user_id}/suspend`
    - `POST /api/v1/identity/users/{user_id}/reinstate`
    - `POST /api/v1/identity/users/{user_id}/deactivate`
    - `POST /api/v1/identity/users/{user_id}/unlock`
    - `GET /api/v1/identity/lifecycle/events` (paginated audit trail search)
- **Repeatable Automated Regression Suite (`tests/test_lifecycle.py`):** 4 tests passing:
  1. `test_user_status_transitions_lifecycle`: Verification of full status progression (`PENDING_ACTIVATION` → `ACTIVE` → `SUSPENDED` → `REINSTATED` → `LOCKED` → `UNLOCKED`) and lifecycle event logging.
  2. `test_deactivation_zero_cascade_safety`: Critical institutional verification confirming account deactivation leaves student admission data, prior academic records, enrollments, staff employee data, qualifications, and affiliations 100% intact.
  3. `test_profile_update_and_audit_event`: Verifying `PROFILE_UPDATED` event logging with metadata listing modified fields.
  4. `test_search_institutional_audit_trail`: Global audit log querying with pagination, user ID filtering, and event type filtering.

##### Stage 3.7: Authentication Foundation (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/core/config.py`: Added JWT configuration (`JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES = 60`, `REFRESH_TOKEN_EXPIRE_DAYS = 7`, `jwt_secret` property).
  - `backend/app/core/security.py`:
    - `create_access_token`: Signed JWT token with claims (`sub`, `username`, `email`, `user_type`, `jti`, `iat`, `exp`, `type="access"`).
    - `create_refresh_token`: Extended signed JWT token with claims (`sub`, `jti`, `iat`, `exp`, `type="refresh"`).
    - `decode_jwt`: JWT signature and expiration verification with explicit `AuthenticationException` handling.
  - `backend/app/platform/identity/models.py`:
    - `UserRefreshToken`: Persisted refresh token sessions with SHA-256 token hashing, client device/IP tracking, and revocation state.
    - `RevokedToken`: Blacklisted token repository indexed by unique `jti` ensuring immediate access invalidation prior to expiration.
  - `backend/app/platform/identity/schemas.py`: `LoginRequest`, `TokenResponse`, `RefreshTokenRequest`, `LogoutRequest`, `TokenRevokeRequest`.
  - `backend/app/platform/identity/repositories.py`:
    - `UserRefreshTokenRepository`: Active token lookup by SHA-256 hash, JTI lookup, session revocation.
    - `RevokedTokenRepository`: Real-time JTI blacklist verification and token invalidation.
  - `backend/app/platform/identity/services.py`:
    - `authenticate`: Login via username or institutional email, Argon2id verification, brute-force protection (lockout after 5 failed attempts for 15 minutes), token pair generation, audit events (`LOGIN_SUCCESS`, `LOGIN_FAILED`, `LOCKED_OUT`).
    - `refresh_tokens`: Validates refresh token, rotates session (marks old token revoked, issues new token pair), audit event (`TOKEN_REFRESH`).
    - `logout`: Immediate access token blacklisting and refresh token revocation, audit event (`LOGOUT`).
    - `revoke_token`: Arbitrary token invalidation by JTI, audit event (`TOKEN_REVOKED`).
    - `get_current_user_from_token`: Resolves active user from unrevoked Bearer token.
  - `backend/app/platform/identity/dependencies.py`: `get_current_user` FastAPI dependency for protected routes.
  - `backend/app/platform/identity/auth_router.py`:
    - `POST /api/v1/auth/login`
    - `POST /api/v1/auth/refresh`
    - `POST /api/v1/auth/logout`
    - `GET /api/v1/auth/me`
    - `GET /api/v1/auth/footprint`
    - `POST /api/v1/auth/revoke`
  - `backend/migrations/versions/20261104_1130_3460f1d24165_create_auth_token_tables.py`: Alembic migration applied to live PostgreSQL 17.
- **Repeatable Automated Regression Suite (`tests/test_auth.py`):** 8 tests passing:
  1. `test_login_success_and_jwt_claims`: Login via username and email, returning signed JWT tokens with claims and logging `LOGIN_SUCCESS`.
  2. `test_login_invalid_password_and_failed_event`: Invalid password returns 401 and logs `LOGIN_FAILED` event with attempt counter.
  3. `test_brute_force_lockout_trigger`: 5 consecutive failed attempts trigger account lockout (`LOCKED_OUT`), subsequent logins blocked until administrative unlock.
  4. `test_login_blocked_for_inactive_statuses`: Inactive statuses (`PENDING_ACTIVATION`, `SUSPENDED`, `DEACTIVATED`) cannot log in.
  5. `test_protected_me_and_footprint_endpoints`: Protected routes require valid Bearer token.
  6. `test_refresh_token_rotation_and_revocation`: Refresh token rotation and rejection of already-used refresh tokens.
  7. `test_logout_blacklists_access_token_and_revokes_refresh`: Immediate token invalidation on logout.
  8. `test_manual_token_revocation`: Explicit token revocation renders access token immediately unusable.

##### Stage 3.8: Integration & Verification (`COMPLETED`)
- **Implemented Components:**
  - `backend/tests/test_phase3_e2e.py`: Comprehensive end-to-end institutional workflow suite validating complete cross-domain integration across all Phase 3 subsystems:
    1. Apex Institutional Hierarchy provisioning (University, Schools, Departments, Research Centres, Programs, Academic Years, Semesters, Batches, Sections).
    2. Student Admission & Academic Progression (Admission, prior 10th/12th educational records, section allocation, roll number assignment, and semester enrollment).
    3. Staff Appointment & Dossier (Appointment, designations, Ph.D. qualifications, and cross-department joint research affiliations).
    4. User Account Provisioning & Linkage (Student & Staff portal user accounts, bidirectional ORM linkage, multi-organizational memberships).
    5. Authentication & Session Lifecycles (Argon2id password verification, JWT access tokens, `/me` profile retrieval, `/footprint` consolidated institutional footprint resolution, refresh token rotation, and logout token revocation).
    6. Identity Lifecycle & Zero-Cascade Safety (Account suspension, reinstatement, and safe deactivation guaranteeing 100% preservation of student academic history, enrollments, staff employment records, qualifications, and affiliations).
- **Automated Regression Test Suite:**
  - Full suite execution: **118 passed out of 118 tests across all 16 test files** in `backend/tests/` (100% passing).
  - Test suites:
    1. `tests/test_api_v1.py` (6 passed)
    2. `tests/test_auth.py` (8 passed)
    3. `tests/test_bootstrap.py` (6 passed)
    4. `tests/test_config.py` (6 passed)
    5. `tests/test_database.py` (9 passed)
    6. `tests/test_exceptions.py` (10 passed)
    7. `tests/test_foundation_e2e.py` (5 passed)
    8. `tests/test_identity.py` (10 passed)
    9. `tests/test_lifecycle.py` (4 passed)
    10. `tests/test_logging.py` (13 passed)
    11. `tests/test_migrations.py` (5 passed)
    12. `tests/test_organization.py` (8 passed)
    13. `tests/test_phase3_e2e.py` (1 passed)
    14. `tests/test_relationships.py` (7 passed)
    15. `tests/test_staff.py` (10 passed)
    16. `tests/test_students.py` (10 passed)
- **Phase 3 Exit Criteria Audit:**
  - [x] Institutional organization model operational with recursive unit tree.
  - [x] Central user identity operational with Argon2id password hashing.
  - [x] Student identity operational with prior records and semester enrollments.
  - [x] Staff identity operational with qualifications and experience, strictly decoupled from RBAC roles.
  - [x] Identity relationships operational with multi-unit memberships and cross-unit affiliations.
  - [x] Identity lifecycle operational with zero cascade deletion on account deactivation.
  - [x] Authentication foundation operational with JWT access tokens, refresh token rotation, and JTI blacklist revocation.
  - [x] Zero hardcoded secrets, full environment-driven configuration.
  - [x] Bidirectional Alembic schema evolution preserved with migrations up to `3460f1d24165`.
  - [x] Repeatable automated regression tests pass (118/118).

---

### Phase 4: RBAC & Authorization
- **Status:** `COMPLETED (100% — All 6 Stages Verified)`
- **Objective:** Build a centralized, policy-driven authorization and access-governance engine for Jeppiaar University ERP following `RBAC.MD` v3.4.
- **Five Disjoint Layers:** Staff Designation (HR), Institutional Appointment (Statutory Office), Application Role (Security Template), User Role Assignment (Scoped Runtime Binding), and Temporary Delegation (Time-Bounded Operational Authority).

#### Stage Breakdown & Status:
| Stage | Stage Name | Status | Automated Test Suite | Result |
|:---:|:---|:---:|:---|:---:|
| **4.1** | **Role & Permission Registry** | `COMPLETED` | `backend/tests/test_stage41_roles_permissions.py` | 11 passed |
| **4.2** | **Organizational Scope Management** | `FROZEN` | `backend/tests/test_stage42_organizational_scope.py` | 15 passed |
| **4.3** | **Attribute-Based & Contextual Authorization** | `COMPLETED` | `backend/tests/test_stage43_unit.py` + `backend/tests/test_stage43_abac_pdp.py` | 14 passed (8 unit + 6 E2E) |
| **4.4** | **Separation of Duties & Delegated Authority** | `COMPLETED` | `backend/tests/test_stage44_sod_delegations.py` | 3 passed |
| **4.5** | **Central Authorization Engine & Enforcement** | `COMPLETED` | `backend/tests/test_stage45_central_engine.py` | 2 passed |
| **4.6** | **Governance, Verification & Integration** | `COMPLETED` | `backend/tests/test_phase4_e2e.py` | 1 passed (164/164 full suite) |

#### Completed Stages Detail:

##### Stage 4.1: Role & Permission Architecture (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/access_control/models.py`: 4 SQLAlchemy 2.x declarative entities inheriting from `AuditBaseModel`:
    1. `Permission`: Atomic authorization primitive with strict `domain:resource:action` naming, `risk_level` (`LOW`, `STANDARD`, `SENSITIVE`, `CRITICAL`), and `is_active` toggle.
    2. `Role`: Scope-agnostic role template with integer `version` for Optimistic Concurrency Control (OCC), `status` (`DRAFT`, `ACTIVE`, `DEPRECATED`, `ARCHIVED`), and `is_system` protection.
    3. `RolePermission`: Many-to-many join mapping connecting roles to permissions with `granted_by_id` audit tracking.
    4. `RoleVersionHistory`: Append-only audit ledger recording full snapshots (`permissions_snapshot` JSONB), version counters, change types, and audit reasons on every mutation.
  - `backend/app/platform/access_control/exceptions.py`: Custom typed exceptions (`OptimisticLockException` 409, `SystemRoleProtectedError` 403, `SelfPrivilegeEscalationError` 403, `RoleDeletionRestrictedError` 409, `RoleNotFoundError` 404, `PermissionNotFoundError` 404).
  - `backend/app/platform/access_control/schemas.py`: Pydantic v2 validation schemas with regex enforcement (`^[a-z0-9_]+:[a-z0-9_]+:[a-z0-9_]+$`), risk level validation, and OCC version tokens.
  - `backend/app/platform/access_control/repositories.py`: Dedicated asynchronous repositories (`PermissionRepository`, `RoleRepository`, `RoleVersionHistoryRepository`) with eager loading (`selectinload`) and explicit collection synchronization.
  - `backend/app/platform/access_control/services.py`: `RoleService` and `PermissionService` coordinating atomic OCC transactions, version history creation, system role immutability guards, and foreign-key `RESTRICT` deletion enforcement.
  - `backend/app/platform/access_control/events.py`: `AccessControlAuditEvent` dispatcher emitting structured security and audit logs (`ROLE_CREATED`, `ROLE_UPDATED`, `ROLE_PERMISSIONS_MODIFIED`, `ROLE_DELETED`, `SELF_PRIVILEGE_ESCALATION_BLOCKED`).
  - `backend/app/platform/access_control/router.py`: REST endpoints mounted under `/api/v1/access-control` (`GET/POST /permissions`, `GET/POST /roles`, `GET/PUT /roles/{id}`, `PUT /roles/{id}/permissions`, `GET /roles/{id}/history`, `DELETE /roles/{id}`).
  - `backend/app/platform/access_control/seed.py`: Versioned, controlled, idempotent seeding script managing 62 canonical permissions and 6 foundational system roles (`SYSTEM_ADMIN`, `REGISTRAR`, `DEAN`, `HOD`, `FACULTY`, `STUDENT`).
  - `backend/migrations/versions/20261104_1234_55c063535e4e_create_access_control_stage41_tables.py`: Alembic migration applied to live PostgreSQL 17.
- **Repeatable Automated Regression Suite (`tests/test_stage41_roles_permissions.py`):** 11 tests passing:
  1. `test_permission_catalog_integrity`: Validates `domain:resource:action` regex and risk levels.
  2. `test_permission_creation_and_filtering`: Validates regex rejection, 409 duplicate handling, and domain filters.
  3. `test_role_creation_and_version_initialization`: Validates role creation at version 1 and history entry generation.
  4. `test_optimistic_concurrency_control_on_metadata`: Confirms stale version counter triggers 409 `OPTIMISTIC_LOCK_CONFLICT`.
  5. `test_optimistic_concurrency_control_on_permissions`: Confirms stale version counter rejection on permission updates.
  6. `test_append_only_version_history_preservation`: Verifies sequential history records and JSONB snapshot integrity across 4 versions.
  7. `test_system_role_protection`: Confirms 403 `SYSTEM_ROLE_PROTECTED` on rename, permission strip, or delete attempts on `is_system=True` roles.
  8. `test_anti_cascading_deletion_enforcement`: Confirms 409 `ROLE_DELETION_RESTRICTED` when deleting roles with history.
  9. `test_inactive_permission_resolution`: Verifies that `is_active=False` permissions are filtered out of active role resolutions.
  10. `test_idempotent_seeder_verification`: Confirms that running the seeder multiple times generates 0 duplicates.
  11. `test_self_privilege_escalation_security_guard`: Confirms `SelfPrivilegeEscalationError` (403) and security alert dispatch.

##### Stage 4.2: Organizational Scope Management (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/access_control/models.py`: Added `UserRoleAssignment` (`user_role_assignments`) entity with zero-cascade `RESTRICT` foreign keys:
    1. Scope boundaries: `UNIVERSITY`, `SCHOOL`, `DEPARTMENT`, `PROGRAM`, `BATCH`, `SECTION`, `FUNCTIONAL_UNIT`, `PERSONAL`.
    2. Temporal validity: `valid_from`, `valid_to`, `status` (`ACTIVE`, `INACTIVE`, `REVOKED`, `EXPIRED`).
    3. Provenance & Audit: `assigned_by_id` (RESTRICT), `approved_by_id`, `revoked_at`, `revocation_reason`.
    4. Eager-loaded bidirectional relationships (`selectin`) with `Role`, `User`, and `OrganizationalUnit`.
  - `backend/app/platform/access_control/exceptions.py`: Added `RoleAssignmentNotFoundError` (404), `DuplicateAssignmentError` (409), `InvalidScopeError` (422), `LastAdministratorProtectionError` (403), `ScopeAccessDeniedError` (403).
  - `backend/app/platform/access_control/schemas.py`: Pydantic v2 schemas: `UserRoleAssignmentCreate`, `UserRoleAssignmentRevoke`, `UserRoleAssignmentResponse`, `ScopeCheckRequest`, `ScopeCheckResponse`, `EffectiveScopeItem`, `EffectivePermissionItem`, `UserEffectiveScopesResponse`.
  - `backend/app/platform/access_control/repositories.py`: `UserRoleAssignmentRepository` providing scoped active lookups, duplicate detection, pagination, and `count_active_by_role_code_and_scope`.
  - `backend/app/platform/access_control/services.py`:
    1. `RoleAssignmentService`: Anti-self-escalation guard (`actor_id != user_id`), active role validation, unit-type compatibility verification, duplicate prevention, and Last Administrator Protection.
    2. `ScopeResolverService`: Multi-tier authorization resolution engine supporting:
       - Instant institutional ALLOW for `UNIVERSITY` scope.
       - Identity matching for `PERSONAL` scope (`target_user_id == user_id`).
       - Strict unit isolation for `FUNCTIONAL_UNIT` scope (no downward or cross-unit inheritance).
       - Recursive parent-chain traversal along `ACADEMIC_LINE` (`University` → `School` → `Department` → `Program` → `Batch` → `Section`) with explicit functional-unit boundary blocking.
       - Independent multi-assignment evaluation with zero privilege bleeding.
  - `backend/app/platform/access_control/events.py`: Audit event dispatching: `assignment_created`, `assignment_revoked`, `scope_access_evaluated`, `self_escalation_blocked`.
  - `backend/app/platform/access_control/router.py`: Mounted REST endpoints:
    - `POST /api/v1/access-control/assignments`: Scoped role assignment creation.
    - `GET /api/v1/access-control/assignments`: Query and filter assignments.
    - `GET /api/v1/access-control/assignments/{id}`: Assignment details.
    - `POST /api/v1/access-control/assignments/{id}/revoke`: Role assignment revocation with reason.
    - `POST /api/v1/access-control/check-scope`: Live permission + scope authorization evaluation.
    - `GET /api/v1/access-control/users/{user_id}/effective-scopes`: Consolidated effective permissions and scopes view.
  - `backend/migrations/versions/20261104_1314_8ce774b7a69e_create_user_role_assignments_stage42_tables.py`: Alembic migration applied to live PostgreSQL 17.
- **Repeatable Automated Regression Suite (`tests/test_stage42_organizational_scope.py`):** 15 tests passing:
  1. `test_assignment_creation_and_retrieval_across_scope_types`: Validates assignment and querying across `UNIVERSITY`, `SCHOOL`, `DEPARTMENT`, `FUNCTIONAL_UNIT`, and `PERSONAL`.
  2. `test_anti_self_escalation_guard_prohibits_self_assignment`: Prohibits actor self-assignment with 403 `SELF_PRIVILEGE_ESCALATION`.
  3. `test_scope_configuration_and_unit_type_validation`: Enforces unit presence, unit type matching, and active role prerequisites.
  4. `test_duplicate_active_assignment_prevention`: Rejects duplicate active assignment with 409 `DUPLICATE_ROLE_ASSIGNMENT`.
  5. `test_academic_line_downward_inheritance`: Confirms Dean with `SCHOOL` scope automatically inherits authority into subordinate departments (CSE, MECH).
  6. `test_cross_school_isolation`: Prohibits Dean of Engineering from exercising authority in School of Management.
  7. `test_functional_unit_strict_isolation`: Confirms functional units (COE) are strictly isolated from academic line inheritance.
  8. `test_personal_scope_evaluation`: Verifies `PERSONAL` scope authorizes access exclusively for own identity records.
  9. `test_multiple_independent_assignments_and_effective_scopes`: Confirms dual assignments evaluate independently without privilege bleeding.
  10. `test_assignment_revocation_and_anti_self_revocation`: Validates revocation workflow, anti-self-revocation block, and immediate access denial.
  11. `test_last_administrator_protection`: Prohibits revoking the final remaining active `SYSTEM_ADMIN` with `UNIVERSITY` scope (403 `LAST_ADMINISTRATOR_PROTECTION`).
  12. `test_foreign_key_restrict_prevents_user_cascade_deletion`: Confirms PostgreSQL `RESTRICT` constraint blocks hard deletion of users with historical assignments.
  13. `test_assignment_lifecycle_temporal_exclusion_and_reassignment`: Verifies past-expired and future-dated assignments are excluded, and reassignment preserves historical revoked records.
  14. `test_authoritative_hierarchy_traversal_with_academic_programs_and_batches`: Confirms upward FK traversal from Section/Batch/Program up to School without relying on naming inferences.
  15. `test_effective_scopes_and_assignments_idor_information_leakage_protection`: Prevents unauthorized enumeration of other users' assignments and effective scopes (403 `PERMISSION_DENIED`).
- **Full Suite Status:** **144 passed out of 144 tests across 18 test files in 35.12s** (100% passing).

##### Stage 4.3: Attribute-Based & Contextual Authorization — PDP/PAP/PEP (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/access_control/attribute_registry.py`: Centrally governed 22-attribute catalog (`DataType`, `AttributeSensitivity`, `ConditionOperator`, `LogicalOperator`) with strict type-specific validation (`UUID`, `STRING`, `INTEGER`, `BOOLEAN`, `DATETIME`, `IP_NETWORK`) and operator compatibility checks.
  - `backend/app/platform/access_control/dsl.py`: Strictly typed `PolicyDSLSchema` (max 10 rules/group, non-empty groups, max nesting depth 2, max 25 rules total), canonical SHA-256 `compute_canonical_content_hash`, `MISSING_ATTRIBUTE` vs legitimate `None` handling, `ConditionEvaluatorV1` with deterministic 3-valued truth tables (`ALL_OF`, `ANY_OF`, `NONE_OF`), `PolicyOutcome` (`PERMIT`, `DENY`, `NOT_APPLICABLE`, `INDETERMINATE`), and unverified placeholder CIDR rejection.
  - `backend/app/platform/access_control/contracts.py` & `pip.py`: Domain integration protocols (`IInstitutionalContextResolver`, `IResourceOwnershipResolver`, `ITemporalWindowResolver`), `PIPResolverRegistry` with default Phase 3 resolvers, 500ms fail-secure timeouts, constant-time synthetic DB sleep on missing resources, Contract 1 vs Contract 2 decoupling, anti-spoofing metadata sanitizer, and live session validation (`UserRefreshToken` / `RevokedToken`).
  - `backend/app/platform/access_control/environment.py`: Trusted proxy right-to-left `X-Forwarded-For` traversal with `MAX_PROXY_HOPS` and ambiguous chain rejection, AAL1/AAL2 `amr` & `mfa_freshness_seconds` derivation, and `VERIFIED`-only `NetworkZone` enforcement.
  - `backend/app/platform/access_control/cache.py`: `AuthzCacheManager` (Valkey/Redis) with `compute_role_vector_hash`, PostgreSQL authoritative version fencing (`users.authz_version`, `roles.version`, `authz_system_state`), transactional outbox synchronization (`access_control_outbox`), and `AUTHORITATIVE_DB_FALLBACK`.
  - `backend/app/platform/access_control/pap_service.py`: `PolicyAdministrationService` (OCC, multi-party SoD author/editor/activator independence, cryptographic `approved_version` + `approved_content_hash` binding, rollback) and `NetworkZoneService`.
  - `backend/app/platform/access_control/pdp.py` & `pep.py`: Centralized `PolicyDecisionPoint` (Deny-Overrides + Default-Deny + fail-secure catch-all + privacy-preserving `AccessControlAuditEventRecord` persistence) and `require_policy` FastAPI PEP dependency masking denials uniformly as `403 ACCESS_DENIED`.
  - `backend/app/platform/access_control/router.py` & `seed.py`: PAP, NetworkZone, `/evaluate`, `/audit-events` endpoints and 7 `access:policy:*` canonical permissions.
  - `backend/migrations/versions/20261204_0020_a1b2c3d4e5f6_create_abac_pdp_stage43_tables.py`: Alembic migration applied to live PostgreSQL 17, adding `users.authz_version`, `policies`, `policy_version_history`, `network_zones`, `access_control_outbox`, `authz_system_state`, `access_control_audit_events`, and PostgreSQL write-once immutability triggers (`trg_immutable_audit`, `trg_immutable_policy_history`).
- **Automated Verification Status:**
  - `backend/tests/test_stage43_unit.py` (8 passed) + `backend/tests/test_stage43_abac_pdp.py` (6 passed, covering `S43-01`–`S43-45`, 50-task concurrency stress test, PostgreSQL write-once triggers, and PEP FastAPI routes).

##### Stage 4.4: Separation of Duties & Delegated Authority (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/access_control/models.py`: Added `SoDConflictRule` (`sod_conflict_rules`), `ApprovalRequest` (`approval_requests` two-person quorum model), and `Delegation` (`delegations` time-bounded operational authority).
  - `backend/app/platform/access_control/sod_delegation_service.py`:
    1. `SoDService`: Evaluates active SoD conflict matrix (`OVERLAPPING` vs `GLOBAL` scopes) across assignments, role permission mutations, and delegations; blocks toxic combinations (`409 SOD_CONFLICT_DETECTED`).
    2. `ApprovalRequestService`: Two-person quorum lifecycle (`PENDING_REVIEW` → `RECOMMENDED` → `APPROVED` → `ENACTED` / `REJECTED` / `CANCELLED` / `EXPIRED`) enforcing strict `requester_id != recommender_id != approver_id` and SoD validation gating.
    3. `DelegationService`: Time-bounded delegations with strict permission & scope containment (`scope_contains`), anti-self-delegation, anti-sub-delegation (`403 SUB_DELEGATION_PROHIBITED`), SoD validation on delegatee, and immediate revocation with `users.authz_version` + `AccessControlOutbox` fencing.
  - `backend/app/platform/access_control/services.py`, `pip.py`, & `pdp.py`: Integrated active, non-expired `Delegation` resolution into `ScopeResolverService`, `get_effective_user_scopes`, `PolicyInformationPoint`, and `PolicyDecisionPoint`.
  - `backend/app/platform/access_control/seed.py`: Added idempotent seeding of the 4 canonical SoD rules (`SOD_EXAM_ENTER_VERIFY`, `SOD_EXAM_VERIFY_PUBLISH`, `SOD_FINANCE_COLLECT_REFUND`, `SOD_STUDENT_CREATE_STATUS`).
  - `backend/app/platform/access_control/router.py`: Mounted REST endpoints under `/api/v1/access-control` (`/sod-rules`, `/sod-rules/check`, `/approvals`, `/approvals/{id}/*`, `/delegations`, `/delegations/{id}/revoke`).
  - `backend/migrations/versions/20261204_0040_b2c3d4e5f6a7_create_sod_delegations_stage44_tables.py`: Alembic migration applied to live PostgreSQL 17.
- **Automated Verification Status:**
  - `backend/tests/test_stage44_sod_delegations.py`: **3 passed** (SoD conflict blocking on assignments & role mutations, two-person quorum lifecycle, delegation containment, anti-sub-delegation, PDP enforcement, and immediate revocation).

##### Stage 4.5: Central Authorization Engine & Enforcement Layer (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/access_control/enforcement.py`: Unified `require_permission` FastAPI dependency and `AuthorizationContext` combining JWT & JTI blacklist validation, proxy-verified IP extraction, live session validation for `CRITICAL` operations, optional two-person quorum approval gating (`X-Approval-Request-ID`), ABAC PDP evaluation, and RBAC + scope + delegation enforcement.
  - `backend/app/platform/access_control/scope_filter.py`: `ScopeQueryFilter` and `build_scope_query_filter` pushing `UNIVERSITY`, `SCHOOL` (with downward `ACADEMIC_LINE` expansion excluding functional units), `DEPARTMENT`, `PROGRAM`, `BATCH`, `SECTION`, `FUNCTIONAL_UNIT`, and `PERSONAL` filters directly into SQLAlchemy `SELECT` queries.
  - `backend/app/platform/access_control/field_authz.py`: `FieldAuthorizationPolicy` enforcing field-level serialization masking (`[RESTRICTED]`) on confidential attributes (`aadhar_number`, `pan_number`, `salary_breakdown`, `bank_account_number`, `counseling_notes`, `psychiatric_notes`).
  - `backend/app/platform/access_control/tasks.py` & `backend/app/platform/identity/services.py`: Worker outbox sync task (`sync_access_control_outbox_task`) and identity status-change cache invalidation hook (`USER_STATUS_CHANGED` outbox + `authz_version` bump).
  - `backend/app/platform/access_control/router.py`: Added `GET /api/v1/access-control/me/authorization-summary` and `POST /api/v1/access-control/cache/sync-outbox`.
- **Automated Verification Status:**
  - `backend/tests/test_stage45_central_engine.py`: **2 passed** (`require_permission`, SQL `ScopeQueryFilter` pushdown, `FieldAuthorizationPolicy`, two-person quorum gate, and identity status-change outbox invalidation).

##### Stage 4.6: Governance, Verification & Integration (`COMPLETED`)
- **Implemented Components:**
  - `backend/app/platform/access_control/models.py`: Added `AccessCertificationCampaign`, `AccessCertificationItem`, and `prev_event_hash` / `event_hash` columns on `AccessControlAuditEventRecord`.
  - `backend/app/platform/access_control/governance_service.py`:
    1. `AccessCertificationService`: Launches scoped access review campaigns snapshotting active `UserRoleAssignment`s, enforces anti-self-certification (`403 SelfPrivilegeEscalationError`), automatically revokes `REVOKED` assignments via `RoleAssignmentService`, and gates campaign completion on zero `PENDING` items.
    2. `AuditVerificationService`: Verifies SHA-256 cryptographic hash-chain continuity (`GENESIS` -> sequential `event_hash`) across `access_control_audit_events`.
  - `backend/app/platform/access_control/pdp.py`: Serialized audit chain tip updates via PostgreSQL transaction advisory lock (`pg_advisory_xact_lock(406001)`) and persisted hash-chained records.
  - `backend/app/platform/access_control/seed.py`: Added `access:certification:manage` and `access:certification:review` canonical permissions.
  - `backend/app/platform/access_control/router.py`: Added `/certifications/campaigns`, `/certifications/items/{id}/decide`, and `/audit-events/verify-chain` endpoints.
  - `backend/migrations/versions/20261204_0050_c3d4e5f6a7b8_create_certification_and_audit_chain_stage46.py`: Alembic migration applied to live PostgreSQL 17.
- **Automated Verification & Phase 4 Exit Criteria Audit:**
  - `backend/tests/test_phase4_e2e.py`: **1 passed** (full Jeppiaar University E2E RBAC + ABAC + SoD + Delegation + Access Certification + Tamper-Evident Audit Hash-Chain verification).
  - **Full Suite Status:** **164 passed out of 164 tests across 23 test files in 33.94s** (100% passing).
  - [x] Role & permission registry operational with OCC, version history, system role protection, and idempotent seeding.
  - [x] Organizational scope management operational with academic line inheritance and functional unit isolation.
  - [x] Contextual ABAC PDP/PAP/PEP operational with 22-attribute registry, restricted DSL, proxy/network/MFA trust, and outbox cache fencing.
  - [x] Separation of Duties matrix, two-person quorum approvals, and time-bounded anti-sub-delegation operational.
  - [x] Unified `require_permission` FastAPI enforcement, `ScopeQueryFilter` SQL pushdown, and `FieldAuthorizationPolicy` operational.
  - [x] Periodic access certification workflows and tamper-evident hash-chained audit logs verified on live PostgreSQL 17.

---

### Phase 5: Governance & Workflow Engine
- **Status:** `COMPLETED` (`100%`)
- **Objective:** Implement the configurable multi-step approval state machine, immutable institutional audit ledger, and resilient multi-channel notification engine defined in `workflow_architecture.md`.
- **Architecture & Key Modules:**
  - `app/platform/audit/` ([models.py](file:///d:/University_ERP/backend/app/platform/audit/models.py), [repositories.py](file:///d:/University_ERP/backend/app/platform/audit/repositories.py), [services.py](file:///d:/University_ERP/backend/app/platform/audit/services.py), [router.py](file:///d:/University_ERP/backend/app/platform/audit/router.py)):
    - `InstitutionalAuditLog` (`institutional_audit_logs`) protected by PostgreSQL write-once trigger `trg_immutable_institutional_audit` (`prevent_audit_and_history_tampering()`).
    - Hash-chain serialization (`pg_advisory_xact_lock(405001)` + unlinked chain tip detection), automatic PII/secret redaction via `redact_audit_evidence`, scoped querying (`ScopeQueryFilter`), and `/api/v1/audit/verify-chain`.
  - `app/platform/notifications/` ([models.py](file:///d:/University_ERP/backend/app/platform/notifications/models.py), [repositories.py](file:///d:/University_ERP/backend/app/platform/notifications/repositories.py), [services.py](file:///d:/University_ERP/backend/app/platform/notifications/services.py), [tasks.py](file:///d:/University_ERP/backend/app/platform/notifications/tasks.py), [router.py](file:///d:/University_ERP/backend/app/platform/notifications/router.py)):
    - `NotificationTemplate`, `Notification`, and `NotificationDeliveryLog` supporting `IN_APP`, `EMAIL`, `PUSH`, and `SMS` channels.
    - Idempotent dispatch (`idempotency_key`), confidential content masking on external channels, resilient failure capture (`FAILED` status + delivery logs without aborting caller workflow transactions), Celery retry worker (`retry_failed_notifications_task`), and `/api/v1/notifications/me` read state APIs.
  - `app/platform/workflows/` ([models.py](file:///d:/University_ERP/backend/app/platform/workflows/models.py), [repositories.py](file:///d:/University_ERP/backend/app/platform/workflows/repositories.py), [services.py](file:///d:/University_ERP/backend/app/platform/workflows/services.py), [tasks.py](file:///d:/University_ERP/backend/app/platform/workflows/tasks.py), [router.py](file:///d:/University_ERP/backend/app/platform/workflows/router.py)):
    - `WorkflowDefinition`, immutable published `WorkflowVersion`, `WorkflowStage`, `WorkflowInstance`, `WorkflowTask`, `WorkflowAction`, and `WorkflowOutbox` via Alembic migration `d4e5f6a7b8c9` (`20261204_0105_d4e5f6a7b8c9_create_phase5_audit_notifications_workflows.py`).
    - Sequential, conditional (`routing_condition`), and parallel gateway (`ALL`, `ANY_ONE`, `QUORUM`) execution; anti-self-approval; RBAC+Scope & active `Delegation` resolution; `EXECUTION` vs `/complete` separation; `CHANGES_REQUESTED`/`RESUBMIT`; `SUSPEND` (pauses SLA)/`RESUME`/`CANCEL`/`REOPEN`; OCC (`current_version`) & action idempotency; SLA warning/Level-2 escalation scan (`process_workflow_sla_escalations_task` & `POST /api/v1/workflows/sla/process`); and scoped operational analytics (`GET /api/v1/workflows/analytics`).
- **Automated Verification & Phase 5 Exit Criteria Audit:**
  - `backend/tests/test_phase5_workflows_audit_notifications.py`: **4 passed** covering institutional audit immutability/redaction/hash-chain verification, resilient multi-channel notification dispatch/masking/retry, workflow conditional/parallel(`ALL`/`ANY_ONE`/`QUORUM`)/delegation/anti-self-approval/lifecycle/OCC/SLA/analytics, and version isolation.
  - **Full Suite Status:** **168 passed out of 168 tests across 24 test files in 38.98s** (100% passing on live PostgreSQL 17).
  - [x] Alembic migration `d4e5f6a7b8c9` applied cleanly (`c3d4e5f6a7b8 -> d4e5f6a7b8c9`); 139 OpenAPI paths verified.
  - [x] Immutable institutional audit logging & SHA-256 hash-chain verification operational.
  - [x] Idempotent, privacy-safe multi-channel notification engine & retry pipeline operational.
  - [x] Configurable workflow engine, SLA escalation, and scoped analytics verified end-to-end.

---

### Phase 6: Frontend Foundation
- **Status:** `COMPLETED` (`100%`)
- **Objective:** Build the institutional design system, role-based responsive shell, navigation rails, TanStack Query API layer, authentication flow, hierarchical portal template engine, and Capacitor Android sync.
- **Architecture & Key Modules:**
  - `src/design-system/`: Brand & department accent tokens ([institutional.ts](file:///d:/University_ERP/frontend/src/design-system/tokens/institutional.ts)), `ThemeProvider` ([ThemeContext.tsx](file:///d:/University_ERP/frontend/src/design-system/themes/ThemeContext.tsx)) with light/dark persistence and CSS variables, [InstitutionalMark.tsx](file:///d:/University_ERP/frontend/src/design-system/brand/InstitutionalMark.tsx), and UI primitives (`Button`, `Card`, `Badge`, `Input`, `Modal`, `Skeleton`, `Toast`).
  - `src/services/` & `src/types/`: Typed API contracts ([types/index.ts](file:///d:/University_ERP/frontend/src/types/index.ts)), single-flight 401 silent refresh fetch wrapper ([services/api/index.ts](file:///d:/University_ERP/frontend/src/services/api/index.ts)), auth client ([services/authentication/index.ts](file:///d:/University_ERP/frontend/src/services/authentication/index.ts)), and notifications/workflow inbox clients ([services/notifications/index.ts](file:///d:/University_ERP/frontend/src/services/notifications/index.ts)).
  - `src/student-portal/`: Specialized programme/specialization registry (`cse-cyber-security`, `mba-finance`, `bsc-physics`) in [templateRegistry.ts](file:///d:/University_ERP/frontend/src/student-portal/registries/templateRegistry.ts), backend footprint context resolver in [contextResolver.ts](file:///d:/University_ERP/frontend/src/student-portal/engine/contextResolver.ts), and permission-filtered [WidgetRenderer.tsx](file:///d:/University_ERP/frontend/src/student-portal/widgets/WidgetRenderer.tsx).
  - `src/app/`, `src/features/`, `src/workspaces/`: `AppProviders` (`QueryClientProvider`, `MotionConfig`, `ThemeProvider`, `ToastProvider`, `AuthProvider`), `RequireAuth`/`RequirePermission` route guards, Zod-validated [LoginPage.tsx](file:///d:/University_ERP/frontend/src/features/authentication/LoginPage.tsx), responsive & Capacitor safe-area [AppShell.tsx](file:///d:/University_ERP/frontend/src/app/layouts/AppShell.tsx), and live workspace pages ([WorkspaceOverviewPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/WorkspaceOverviewPage.tsx), [WorkflowInboxPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/WorkflowInboxPage.tsx), [NotificationsPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/NotificationsPage.tsx), [IdentityProfilePage.tsx](file:///d:/University_ERP/frontend/src/workspaces/IdentityProfilePage.tsx)).
- **Automated Verification & Phase 6 Exit Criteria Audit:**
  - `pnpm run test` ([phase6.test.tsx](file:///d:/University_ERP/frontend/src/__tests__/phase6.test.tsx)): **6 passed** (brand/department tokens, dark/light theme switching, specialized portal template resolution, permission widget filtering, 401 silent refresh retry, and Zod login validation).
  - `pnpm run build`: `tsc -b && vite build` clean (`dist/` generated in `4.04s`).
  - `pnpm run cap:sync`: Web bundle synced cleanly to `frontend/android/app/src/main/assets/public`.
  - [x] Deep Emerald (`#064E3B`) / Royal Gold (`#C5A04B`) institutional tokens & adaptive dark mode operational.
  - [x] Role-switched workspace shell, mobile Capacitor safe-area navigation, and permission-filtered widgets operational.
  - [x] Authenticated API client with automatic JWT refresh and live Phase 5 notification/workflow hooks operational.

---

### Phase 7: Core ERP Modules
- **Status:** `COMPLETED` (`100%`)
- **Objective:** Implement the core university transactional operations across Academics, Attendance, Examinations, and Finance end-to-end on PostgreSQL 17, FastAPI, and the React + Capacitor frontend.
- **Architecture & Key Modules:**
  - `backend/app/domains/academics/` ([models.py](file:///d:/University_ERP/backend/app/domains/academics/models.py), [services.py](file:///d:/University_ERP/backend/app/domains/academics/services.py), [router.py](file:///d:/University_ERP/backend/app/domains/academics/router.py)): `CourseOffering`, capacity-enforced `CourseEnrollment`, room/faculty/section conflict-checked `TimetableSlot`, and scoped query enforcement.
  - `backend/app/domains/attendance/` ([models.py](file:///d:/University_ERP/backend/app/domains/attendance/models.py), [services.py](file:///d:/University_ERP/backend/app/domains/attendance/services.py), [router.py](file:///d:/University_ERP/backend/app/domains/attendance/router.py)): `AttendanceSession` & `AttendanceRecord` with HOD verification lock, 75% eligibility computation, and automated idempotent shortage alerts via `NotificationService`.
  - `backend/app/domains/examinations/` ([models.py](file:///d:/University_ERP/backend/app/domains/examinations/models.py), [services.py](file:///d:/University_ERP/backend/app/domains/examinations/services.py), [router.py](file:///d:/University_ERP/backend/app/domains/examinations/router.py)): `ExamSchedule`, attendance+fee eligibility-gated `ExamRegistration` & hall tickets, `ExamMark` Maker-Checker-Publisher Separation of Duties, and COE result publication + letter grade/GPA calculation.
  - `backend/app/domains/finance/` ([models.py](file:///d:/University_ERP/backend/app/domains/finance/models.py), [services.py](file:///d:/University_ERP/backend/app/domains/finance/services.py), [router.py](file:///d:/University_ERP/backend/app/domains/finance/router.py)): `FeeStructure`, idempotent `StudentFeeInvoice`, `FeePayment` with overpayment prevention, SoD collector-vs-verifier separation, and balance-reversing refunds.
  - **Alembic Migration:** `e5f6a7b8c9d0` ([20261204_0200_e5f6a7b8c9d0_create_phase7_core_erp_tables.py](file:///d:/University_ERP/backend/migrations/versions/20261204_0200_e5f6a7b8c9d0_create_phase7_core_erp_tables.py)) provisioning 11 relational tables (`d4e5f6a7b8c9 -> e5f6a7b8c9d0`; 162 OpenAPI paths).
  - **Frontend Modules:** Typed API service ([services/erp/index.ts](file:///d:/University_ERP/frontend/src/services/erp/index.ts)) and workspace pages ([AcademicsPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/AcademicsPage.tsx), [AttendancePage.tsx](file:///d:/University_ERP/frontend/src/workspaces/AttendancePage.tsx), [ExaminationsPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/ExaminationsPage.tsx), [FinancePage.tsx](file:///d:/University_ERP/frontend/src/workspaces/FinancePage.tsx)) routed in [AppShell.tsx](file:///d:/University_ERP/frontend/src/app/layouts/AppShell.tsx) and [router/index.tsx](file:///d:/University_ERP/frontend/src/app/router/index.tsx).
- **Automated Verification & Phase 7 Exit Criteria Audit:**
  - `backend/tests/test_phase7_core_erp_e2e.py`: **1 passed** (full Academics + Timetable Conflict + Attendance 75% Shortage + Finance Partial/Full/Overpay/SoD/Refund + Exam Eligibility/Hall Ticket/Maker-Checker-Publisher SoD + Audit Chain verification).
  - **Backend Full Suite:** **169 passed across 25 test files in 40.69s** on live PostgreSQL 17.
  - **Frontend Suite & Build:** `pnpm run test` **8 passed across 2 files** ([phase6.test.tsx](file:///d:/University_ERP/frontend/src/__tests__/phase6.test.tsx), [phase7.test.tsx](file:///d:/University_ERP/frontend/src/__tests__/phase7.test.tsx)); `tsc -b && vite build` clean (`4.10s`); `cap sync` synced cleanly (`0.112s`).
  - [x] Course offerings, conflict-checked timetables, and student enrollments operational.
  - [x] Attendance register locking and automated 75% shortage alerts operational.
  - [x] Fee invoicing, SoD payment verification, and refund balancing operational.
  - [x] Eligibility-gated exam hall tickets and Maker-Checker-Publisher grading operational.

---

### Phase 8: Advanced Institutional Modules
- **Status:** `COMPLETED` (`100%`)
- **Objective:** Implement Placements, Research & IQAC accreditation, Academic Mentorship, strictly isolated Clinical Counselling (`wellbeing`), and Campus Operations (Hostel, Transport, Library) across backend and frontend.
- **Architecture & Key Modules:**
  - `backend/app/domains/placements/` ([models.py](file:///d:/University_ERP/backend/app/domains/placements/models.py), [services.py](file:///d:/University_ERP/backend/app/domains/placements/services.py), [router.py](file:///d:/University_ERP/backend/app/domains/placements/router.py)): Corporate directory, CGPA-gated `PlacementDrive`, student `PlacementApplication`, and offer verification/notifications (`/api/v1/placements/*`).
  - `backend/app/domains/research/` ([models.py](file:///d:/University_ERP/backend/app/domains/research/models.py), [services.py](file:///d:/University_ERP/backend/app/domains/research/services.py), [router.py](file:///d:/University_ERP/backend/app/domains/research/router.py)): Sponsored `ResearchProject`, `ResearchPublication`, and `IQACQualityRecord` with SoD verification (`/api/v1/research/*`).
  - `backend/app/domains/mentorship/` ([models.py](file:///d:/University_ERP/backend/app/domains/mentorship/models.py), [router.py](file:///d:/University_ERP/backend/app/domains/mentorship/router.py)) & isolated `backend/app/domains/wellbeing/` ([models.py](file:///d:/University_ERP/backend/app/domains/wellbeing/models.py), [router.py](file:///d:/University_ERP/backend/app/domains/wellbeing/router.py)): Academic advisory separated strictly from `CounsellingCase` clinical notes (`counselor_user_id` ownership check blocking Dean, Admin, and peer counselors).
  - Campus Operations: `hostel/` ([models.py](file:///d:/University_ERP/backend/app/domains/hostel/models.py), [router.py](file:///d:/University_ERP/backend/app/domains/hostel/router.py)), `transport/` ([models.py](file:///d:/University_ERP/backend/app/domains/transport/models.py), [router.py](file:///d:/University_ERP/backend/app/domains/transport/router.py)), and `library/` ([models.py](file:///d:/University_ERP/backend/app/domains/library/models.py), [router.py](file:///d:/University_ERP/backend/app/domains/library/router.py)) with row-locked capacity checks and overdue fine computation.
  - **Alembic Migration:** `f6a7b8c9d0e1` ([20261204_0300_f6a7b8c9d0e1_create_phase8_advanced_modules.py](file:///d:/University_ERP/backend/migrations/versions/20261204_0300_f6a7b8c9d0e1_create_phase8_advanced_modules.py)) provisioning 18 tables (`e5f6a7b8c9d0 -> f6a7b8c9d0e1`; 184 OpenAPI paths); 14 canonical Phase 8 permissions added in [seed.py](file:///d:/University_ERP/backend/app/platform/access_control/seed.py#L687-L700).
  - **Frontend Modules:** [PlacementsPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/PlacementsPage.tsx), [ResearchPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/ResearchPage.tsx), and [CampusOpsPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/CampusOpsPage.tsx) wired in [AppShell.tsx](file:///d:/University_ERP/frontend/src/app/layouts/AppShell.tsx) and [router/index.tsx](file:///d:/University_ERP/frontend/src/app/router/index.tsx).
- **Automated Verification & Phase 8 Exit Criteria Audit:**
  - `backend/tests/test_phase8_advanced_modules_e2e.py`: **1 passed** (Placements CGPA gating & offer alerts, Research & IQAC SoD verification, Mentorship vs strict `403` isolation of Counselling clinical notes, Hostel capacity/vacate, Transport seats, Library loans & overdue fines).
  - **Backend Full Suite:** **170 passed across 26 test files in 45.64s** on live PostgreSQL 17.
  - **Frontend Suite & Build:** `pnpm run test` **8 passed**; `tsc -b && vite build` succeeded (`4.43s`, 2,682 modules); `cap sync` synced cleanly (`0.174s`).
  - [x] Corporate placement drives, offer verification, and student notifications operational.
  - [x] Sponsored research grants and IQAC SoD verification operational.
  - [x] Clinical counselling notes strictly isolated from mentorship and school/admin hierarchies.
  - [x] Hostel, transport, and library concurrency/capacity controls operational.

---

### Phase 9: Integration & Intelligence
- **Status:** `COMPLETED` (`100%`)
- **Objective:** Deliver cross-domain executive KPI telemetry, scheduled reporting snapshots, automated broadcast communications, and hardware biometric attendance sync.
- **Architecture & Key Modules:**
  - `backend/app/domains/communications/` ([models.py](file:///d:/University_ERP/backend/app/domains/communications/models.py), [services.py](file:///d:/University_ERP/backend/app/domains/communications/services.py), [tasks.py](file:///d:/University_ERP/backend/app/domains/communications/tasks.py), [router.py](file:///d:/University_ERP/backend/app/domains/communications/router.py)): `CommunicationCampaign` targeted broadcasts via Phase 5 `NotificationService`, `ScheduledReport` & `ReportSnapshot` execution, and live `compute_executive_kpis` (`/api/v1/communications/executive-kpis`).
  - `backend/app/domains/attendance/` ([models.py](file:///d:/University_ERP/backend/app/domains/attendance/models.py), [services.py](file:///d:/University_ERP/backend/app/domains/attendance/services.py), [router.py](file:///d:/University_ERP/backend/app/domains/attendance/router.py)): `BiometricPunchLog` batch sync (`/api/v1/attendance/biometric-sync`) with idempotent replay protection and Staff `biometric_id` / Student `admission_number` matching.
  - **Alembic Migration:** `a7b8c9d0e1f2` ([20261204_0400_a7b8c9d0e1f2_create_phase9_intelligence_and_biometric.py](file:///d:/University_ERP/backend/migrations/versions/20261204_0400_a7b8c9d0e1f2_create_phase9_intelligence_and_biometric.py)) (`f6a7b8c9d0e1 -> a7b8c9d0e1f2`; 190 OpenAPI paths); 4 Phase 9 canonical permissions seeded in [seed.py](file:///d:/University_ERP/backend/app/platform/access_control/seed.py#L698-L702).
  - **Frontend Intelligence Dashboard:** [AnalyticsPage.tsx](file:///d:/University_ERP/frontend/src/workspaces/AnalyticsPage.tsx) wired in [AppShell.tsx](file:///d:/University_ERP/frontend/src/app/layouts/AppShell.tsx) and [router/index.tsx](file:///d:/University_ERP/frontend/src/app/router/index.tsx).
- **Automated Verification & Phase 9 Exit Criteria Audit:**
  - `backend/tests/test_phase9_intelligence_e2e.py`: **1 passed** (biometric matching & idempotency, department broadcast dispatch, scheduled report snapshot & worker execution, and live executive KPI aggregation).
  - **Backend Full Suite:** **171 passed across 27 test files in 43.79s** on live PostgreSQL 17.
  - **Frontend Suite & Build:** `pnpm run test` **8 passed**; `tsc -b && vite build` clean (`3.86s`, 2,683 modules); `cap sync` synced (`0.16s`).
  - [x] Real-time executive KPI aggregation across all ERP modules operational.
  - [x] Scheduled report snapshots & background worker execution operational.
  - [x] Idempotent multi-channel broadcast campaigns & biometric terminal sync operational.

---

### Phase 10: Security & Quality Assurance
- **Status:** `COMPLETED` (`100%`)
- **Objective:** Validate platform security boundaries, adversarial threat scenarios (`Architecture.md §11.2`), concurrency safety, latency SLAs, and frontend route/XSS protections.
- **Hardening & Verification:**
  - **Security Middleware & Config:** Enforced `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin` headers in [middleware.py](file:///d:/University_ERP/backend/app/core/middleware.py#L71-L91); added Capacitor mobile origins (`https://localhost`, `capacitor://localhost`) in [config.py](file:///d:/University_ERP/backend/app/core/config.py#L86-L95); audited 126 protected Phase 4–9 OpenAPI paths.
  - **Backend Adversarial & Concurrency QA** ([test_phase10_security_qa.py](file:///d:/University_ERP/backend/tests/test_phase10_security_qa.py)): **4 passed in 3.89s** covering tampered/unsigned (`alg=none`)/expired/blacklisted JWTs, anonymous blocks across all protected domains, Student IDOR & Faculty/System Admin/Dean privilege boundary blocks (`403`), SQL injection resilience with masked errors, concurrent `SELECT FOR UPDATE` bed-allocation race protection, and `< 200ms` p95 concurrent latency SLA.
  - **Frontend Security QA** ([phase10_security_qa.test.tsx](file:///d:/University_ERP/frontend/src/__tests__/phase10_security_qa.test.tsx)): **3 passed** covering unauthenticated `/login` redirect, `403 Access Restricted` permission guard, and XSS script escaping in rendered notification payloads.
  - **Full Regression Totals:** Backend **175 passed across 28 test files in 47.31s** on PostgreSQL 17; Frontend `pnpm run test` **11 passed across 3 files**; `tsc -b && vite build` clean (`4.21s`).
  - [x] Zero unintended open protected endpoints; JWT tampering & replay blocked.
  - [x] All `Architecture.md §11.2` adversarial escalation & counselling isolation tests pass.
  - [x] Concurrent `FOR UPDATE` race integrity & p95 `< 200ms` latency verified.

---

### Phase 11: Production Deployment
- **Status:** `COMPLETED` (100%)
- **Implemented Modules & Production Artifacts:**
  - **Asynchronous Worker & Scheduler (`backend/app/workers/celery_app.py`):** Configured Celery application (`university_erp`) and Celery Beat schedule registering `university_erp.notifications.retry_failed`, `university_erp.workflows.process_sla`, and `university_erp.intelligence.run_reports`.
  - **Hardened Production Containers & Stack (`compose.prod.yaml`, `.env.prod.example`):**
    - `backend/Dockerfile.prod`: Non-root `erpuser` multi-worker Uvicorn container executing `alembic upgrade head` on startup with `HEALTHCHECK`.
    - `frontend/Dockerfile.prod`: Multi-stage Node 20 `pnpm run build` → `nginx:1.27-alpine` SPA container serving on port `8080` with `HEALTHCHECK`.
    - `compose.prod.yaml`: Full 7-service production orchestration (`postgres`, `valkey`, `backend`, `celery_worker`, `celery_beat`, `frontend`, `nginx`) with optional `.env.prod` loading (`required: false`) and `.env.prod.example` template.
  - **TLS/HTTPS Reverse Proxy (`deploy/nginx/university_erp.conf`):** Configured TLS 1.2/1.3 termination, HTTP→HTTPS redirect, HSTS and security headers, rate limiting on `/api/v1/auth/login`, and upstream keepalive proxying.
  - **Backup & Disaster Recovery (`deploy/scripts/backup_postgres.sh`, `deploy/scripts/backup_postgres.ps1`, `deploy/scripts/verify_restore.ps1`):** Automated PostgreSQL dump with SHA-256 verification and ephemeral database restore validation.
  - **CI/CD Automation (`.github/workflows/ci-cd.yml`):** Added GitHub Actions pipeline covering `backend-ci`, `frontend-ci`, and `container-validation`.
  - **Concurrency / Async Fix (`backend/app/platform/access_control/services.py`):** Captured `assignment_uuid`, `user_uuid`, and `role_code` before `assignment_repo.update(...)` inside `revoke_assignment` so `AccessControlOutbox` and audit event emission never trigger a post-update lazy-load `MissingGreenlet`.
- **Verification Results:**
  - **Production Compose Validation:** `docker compose -f compose.prod.yaml --env-file .env.prod.example config --quiet` passed with exit code `0`.
  - **Live Backup & Restore Verification:** Live `pg_dump` against `erp_postgres` (SHA-256 `2121C31D883D4E2F9021CB93CC6093AB60B76F4CE1A1CEF53D0C6D4F9ED9BD50`) restored into an ephemeral database confirming **87 public tables**, followed by cleanup.
  - **Backend Regression Suite (`backend/tests/test_phase11_production_readiness.py` + Full Suite):** **178 passed** (`6 warnings`) in `49.51s` against PostgreSQL 17 (`pytest tests -q -p no:cacheprovider`).
  - **Frontend & Mobile Sync Verification:** `vitest run` **11 passed** across `3` files (`phase6.test.tsx`, `phase7.test.tsx`, `phase10_security_qa.test.tsx`); `tsc -b && vite build` transformed `2683` modules in `5.03s`; `cap sync` completed in `0.126s` into `frontend/android/app/src/main/assets/public`.
  - [x] Production containers, TLS Nginx reverse proxy, and Celery worker/beat app configured and validated.
  - [x] Automated PostgreSQL backup & 87-table restore drill verified.
  - [x] Full backend (`178/178`), frontend (`11/11` + Vite build + Capacitor sync), and Compose checks pass with zero failures.

---

## 3. Technology Stack Reference Baseline

| Component | Selected Technology | Version | Purpose |
|---|---|---|---|
| **Backend Framework** | FastAPI | `^0.115` (`0.162.0`) | High-performance async REST API & OpenAPI docs |
| **ORM / Database Access**| SQLAlchemy | `^2.0` (`2.1.6`) | Database abstraction, typing, and relationship mapping |
| **Data Validation** | Pydantic | `^2.10` (`2.14.2`) | Schema enforcement, request/response serialization |
| **Schema Migrations** | Alembic | `^1.14` (`1.20.1`) | Version-controlled database schema evolution |
| **Primary Database** | PostgreSQL | `17` | Relational transactional persistence |
| **Cache & Broker** | Valkey / Redis | `8.x` | In-memory cache, rate limiting, and message queue |
| **Background Processing**| Celery | `^5.4` (`5.6.3`) | Asynchronous task execution & scheduled jobs |
| **Frontend Framework** | React | `19.0.0` | Declarative component UI |
| **Language & Typings** | TypeScript | `5.8.2` | Static type safety across all frontend components |
| **Bundler & Tooling** | Vite | `6.2.1` | Ultra-fast development server & production bundler |
| **Styling & Tokens** | Tailwind CSS | `3.4.17` | Utility-first institutional design system |
| **Mobile Runtime** | Capacitor | `7.0.1` | Cross-platform bridge compiling to Native Android APK |
| **Icons System** | Lucide React | `1.16.0` | Accessible, clean line-art UI iconography |
| **Local Orchestration** | Docker Compose | `v2` | Service containerization and local dev isolation |

---

## 4. Phase Execution Framework

Every phase in this roadmap is executed using this strict 7-step quality lifecycle:

```
[1. Objective] ──> [2. Architecture] ──> [3. Structure] ──> [4. Implementation] 
                                                                    │
[7. Exit Criteria] <── [6. Documentation] <── [5. Testing] <────────┘
```

1. **Objective:** Define explicit business and technical requirements for the phase.
2. **Architecture:** Formulate schemas, sequence flows, and component interactions before coding.
3. **Structure:** Establish exact directory layouts, filenames, and interface contracts.
4. **Implementation:** Develop features incrementally with clean typing and zero mock strings.
5. **Testing:** Verify with automated tests, health checks, and end-to-end validation.
6. **Documentation:** Update architectural specs, API documentation, and phase logs.
7. **Exit Criteria:** Formally audit all completion conditions before unlocking subsequent phases.

