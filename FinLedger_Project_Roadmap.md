# FinLedger --- Detailed Project Roadmap

**Last updated:** 16 December 2026\
**Document type:** Living product and engineering specification\
**Repository:** `D:\Switch-Resume-Projects\FinLedger`

> This roadmap describes the agreed project direction, expected
> behaviour, purpose, acceptance criteria, implementation
> responsibilities, and test expectations. Completed work is
> distinguished from planned scope. Where a future feature still needs
> product or technical decisions, those items are explicitly marked
> **Open decision** rather than treated as finalized requirements.

------------------------------------------------------------------------

## 1. Product vision

FinLedger is a full-stack simulated financial management platform built
to demonstrate production-minded software engineering. It models users,
customer accounts, financial transactions, a double-entry ledger,
analytics, caching, background jobs, observability, and an AI-assisted
financial interface.

It does **not** connect to real banks, hold real funds, or process real
payments. All accounts, balances, and transactions are simulated
application data.

The project should demonstrate: - Financial correctness and database
integrity, not just CRUD. - Secure authentication and resource-level
authorization. - Atomic operations and safe concurrent behaviour. -
Maintainable layered backend architecture. - A usable React frontend
with complete loading/error/empty states. - Automated tests, CI,
operational visibility, and deployment discipline. - Engineering
decisions that can be explained in code review and interviews.

## 2. Technology baseline

**Backend:** Python, FastAPI, SQLAlchemy 2.0 Async, PostgreSQL 17,
Alembic, Pydantic, JWT, Pytest, HTTPX, pytest-asyncio, Ruff, Mypy.

**Frontend:** React 19, JavaScript (not TypeScript), Vite 8, Tailwind
CSS v4, React Router 7, TanStack Query, Axios, React Hook Form, Zod,
Recharts, Lucide.

**Infrastructure:** Docker, Docker Compose, GitHub Actions CI/CD, Nginx,
Redis, and Celery. Redis caching, background statement exports, and
observability are delivered together in Feature 8.

Keep the established stack unless a real requirement justifies a change.
The frontend remains JavaScript, not TypeScript.

## 3. Roadmap at a glance

  -------------------------------------------------------------------------
  \#                Feature           Status            Main outcome
  ----------------- ----------------- ----------------- -------------------
  1                 User Registration Completed         Secure user
                                                        creation

  2                 Authentication    Completed         Login and protected
                                                        resources

  3                 Account           Completed         Users manage their
                    Management                          own accounts

  4                 Double-Entry      Completed         Correct deposits,
                    Ledger &                            withdrawals,
                    Transactions                        transfers

  5                 Ledger            Completed         Database-enforced
                    Reliability &                       integrity and
                    Reversals                           compensating
                                                        reversals

  6                 Account           Completed         Dedicated account
                    Management                          UI, details,
                    Enhancements                        closure workflow

  7                 Spending          Completed         Accurate financial
                    Analytics &                         summaries and
                    Financial                           trends
                    Insights                            

  8                 Caching, Jobs &   Completed         Faster analytics,
                    Observability                       asynchronous exports,
                                                        operational visibility

  9                 AI Financial      Completed locally Private, read-only
                    Assistant                           answers grounded in
                                                        user data

  10                Production        Planned           Secure, deployable,
                    Readiness                           documented
                                                        application
  -------------------------------------------------------------------------

### Standard delivery workflow

For every feature: 1. Confirm purpose, user behaviour, boundaries, and
acceptance criteria. 2. Inspect existing code and conventions before
changing anything. 3. Agree on data model, API, and migration impact. 4.
Implement backend rules and authorization. 5. Add appropriate unit,
repository, integration, and concurrency tests. 6. Run migrations and
backend quality checks. 7. Implement frontend workflows and API
integration. 8. Validate loading, empty, success, validation,
authorization, and failure states. 9. Review against acceptance
criteria. 10. Commit and merge through the agreed Git workflow. 11.
Update this roadmap and the project master context using verified
results.

A feature is not complete merely because its happy path works.

------------------------------------------------------------------------

# 4. Feature specifications

## Feature 1 --- User Registration

**Status:** Completed.

**Purpose:** Let a new person create a FinLedger identity to which their
accounts and activity can be securely associated.

**Expected behaviour:** - Visitor submits registration details. -
Backend validates input and rejects invalid or duplicate identity
data. - Password is hashed; plaintext password is never stored. -
Successful registration creates a user and returns a safe response. -
Frontend displays validation and server errors clearly.

**Requirements:** - Unique email enforced by the database. - Secure
password hashing and verification. - API schemas separated from ORM
models. - No password or secret values in logs or responses. -
Predictable handling of duplicate registration.

**Acceptance criteria:** - Valid registration creates one user. -
Duplicate email and invalid input are rejected. - Stored password hash
is not the submitted password and can be verified. - Sensitive fields
are never returned. - Tests cover success, duplicate identity,
validation, and password handling.

**Deliverables:** Registration endpoint/schemas, user persistence,
password utilities, registration UI, automated tests.

## Feature 2 --- Authentication

**Status:** Completed.

**Purpose:** Authenticate users and protect private FinLedger resources.

**Expected behaviour:** - Registered user logs in with valid
credentials. - Backend verifies password hash and issues configured
token(s). - Protected endpoints identify the current user from verified
authentication data. - Invalid, malformed, or expired credentials are
rejected. - Frontend handles login, logout, protected routes, and
authentication restoration.

**Requirements:** - Centralized JWT signing and verification. - Validate
expiry and relevant claims. - Reusable current-user dependency. - Never
trust a client-supplied user ID as proof of identity. - Keep token
handling consistent across navigation and refresh.

**Acceptance criteria:** - Valid credentials authenticate the correct
user. - Invalid credentials and invalid/expired tokens are rejected. -
Users cannot impersonate others by changing request identifiers. -
Protected routes reject unauthenticated requests. - Tests cover token
validation and access control.

**Deliverables:** Login endpoint, token utilities, current-user
dependency, protected routes, frontend auth context and API integration.

## Feature 3 --- Account Management

**Status:** Backend complete and merged. Frontend implementation exists;
verify end-to-end status before declaring the whole feature accepted.

**Purpose:** Let users create and manage simulated financial accounts
while protecting ownership and balance integrity.

**Expected behaviour:** - User creates, lists, views, and updates
permitted account metadata. - User can close an eligible account. - Only
the owner can access or modify an account. - Account balance cannot be
edited through account CRUD. - An account with a non-zero balance cannot
be closed. - Closed accounts cannot be used for new transactions.

**Requirements:** - Unique account number stored as a string. - Account
ownership linked to authenticated user. - Validate account type,
currency, and editable fields. - Money uses Python `Decimal` and
PostgreSQL `NUMERIC(15,2)`. - Balance changes occur only through ledger
workflows. - Cross-user account access follows the established not-found
behaviour. - Closed accounts cannot be updated or closed again.

**Acceptance criteria:** - Account creation assigns authenticated
ownership. - List/detail/update/close are user-scoped. - Another user's
account cannot be read or modified. - CRUD cannot change balance. -
Non-zero-balance closure is rejected. - Closed accounts cannot
transact. - Tests cover ownership, validation, closure, and balance
protection.

**Deliverables:** Account model/migration/repository/service/schemas/API
and account UI/API integration.

## Feature 4 --- Double-Entry Ledger & Transactions

**Status:** Backend implemented. Previously reported verification: 105
tests passed, 91.37% coverage, Ruff clean, Mypy clean. These are
historical results; rerun checks after relevant changes. Frontend
completion is tracked separately.

**Purpose:** Record deposits, withdrawals, and transfers as balanced
accounting transactions. Ledger entries are the accounting record;
customer-facing balances update atomically with the journal.

### Expected accounting behaviour

**Deposit A** - Debit system Cash/Clearing asset ledger account by A. -
Credit customer liability ledger account by A. - Increase customer
account balance by A.

**Withdrawal A** - Debit customer liability ledger account by A. -
Credit system Cash/Clearing asset ledger account by A. - Decrease
customer balance by A; reject insufficient funds.

**Transfer A** - Debit source customer liability by A. - Credit
destination customer liability by A. - Decrease source balance and
increase destination balance by A. - Use one journal with corresponding
entries.

**Invariants and requirements:** - Every posted journal balances: total
debits equal total credits. - Entry amount is positive. - Use `Decimal`
and `NUMERIC(15,2)`, never float arithmetic. - Journal, entries, and
account balance changes commit atomically. - Customer accounts map to
customer liability ledger accounts. - System Cash/Clearing account has
no fake user. - No duplicate running balance on `ledger_accounts`. -
Validate ownership, active status, currency, and sufficient funds. -
Lock balance-sensitive account rows with `SELECT FOR UPDATE`. - Lock
transfer accounts in deterministic UUID order. - Support idempotency
keys and request fingerprint conflict detection. - History, summary, and
detail are user-scoped.

**API surface:** - `POST /api/v1/transactions/deposit` -
`POST /api/v1/transactions/withdrawal` -
`POST /api/v1/transactions/transfer` -
`GET /api/v1/transactions/history` -
`GET /api/v1/transactions/summary` -
`GET /api/v1/transactions/{transaction_id}`

**Acceptance criteria:** - All three operations create balanced
journals. - Balances are correct after successful operations. - Invalid
amounts, overdrafts, inactive accounts, and unauthorized access are
rejected. - Failure leaves no partial journal, entries, or balance
changes. - Identical idempotent retries do not duplicate financial
effects. - Reusing a key with a different payload is rejected. -
Concurrent operations cannot cause overdraft or inconsistent state. -
History and detail enforce visibility rules.

**Deliverables:** Ledger
models/migration/repositories/services/schemas/APIs, transaction UI, and
integration/concurrency tests.

## Feature 5 --- Ledger Reliability & Reversals

**Status:** Completed and merged to `main`.

**Purpose:** Enforce critical ledger rules in PostgreSQL, make posted
financial history immutable, and correct posted transactions through
compensating entries rather than editing history.

This feature has two phases. Complete and verify Phase 1 before starting
Phase 2.

### Phase 1 --- Database-enforced ledger integrity

**Intended lifecycle:** 1. Create journal as `draft`. 2. Insert debit
and credit entries. 3. Validate the complete journal. 4. Transition
`draft` → `posted`. 5. Commit.

A draft or incomplete journal must not survive commit.

**Database invariants:** - Every committed journal is posted. - Every
posted journal has at least one entry. - Debit total equals credit total
and is positive. - Entries can be inserted, updated, or deleted only
while the parent journal is draft. - Posted journal cannot be updated or
deleted. - Posted entries cannot be inserted, updated, or deleted. -
Only permitted status transition is `draft` → `posted`. - Posted journal
metadata is immutable. - Moving an entry validates both old and new
parent journals. - Normal application-role SQL DML cannot bypass the
protections.

**Concurrency and migration requirements:** - Entry mutations and
posting serialize on the parent journal row. - When moving entries,
parent locks are acquired in deterministic order. - Final balance
validation occurs at commit, not at an intermediate ORM flush. - Use
PostgreSQL deferred constraint triggers where required. - Validate
existing records before enabling protections; fail clearly if existing
data is invalid. - Preserve valid posted history. - Create a new
migration on top of the current head; do not edit historical
migrations. - Downgrade removes triggers/functions and restores the
previous status constraint without deleting financial history. Reject
incompatible draft data safely.

**Tests:** - Valid draft → entries → posted. - Draft cannot commit. -
Empty or unbalanced journal cannot post. - Balanced journal can post. -
Cannot insert entries into posted journal. - Cannot update/delete posted
entries. - Cannot update posted journal metadata or delete posted
journal. - Invalid status transition rejected. - Entry move validates
both journals. - Concurrent entry mutation and posting cannot create
invalid state. - Upgrade preserves valid data and fails safely for
invalid legacy data. - Downgrade removes protections without deleting
records.

Use real PostgreSQL integration tests. SQLite or mocked trigger
behaviour cannot prove PostgreSQL trigger semantics. Test the actual
top-level commit boundary: nested savepoint fixtures may not fire
initially deferred constraints at the same point as a genuine
transaction commit. Use independent transactions that genuinely commit
to the isolated test database.

Test cleanup must be adapted because immutability triggers block normal
DELETE. Any cleanup bypass must be limited to an explicitly verified
isolated test database. Never weaken production protections or run
cleanup against production.

**Phase 1 acceptance criteria:** - PostgreSQL enforces the invariants
independently of service validation. - Existing Feature 4 API behaviour
remains compatible. - Rollback, idempotency, and concurrency regressions
continue passing. - Direct SQL violations fail. - Real commit-boundary
tests prove deferred validation. - Migration upgrade/downgrade is
reviewed and tested. - Ruff, Mypy, and full backend tests pass. - No
reversal logic is mixed into Phase 1.

### Phase 2 --- Transaction reversals

**Purpose:** Correct a posted transaction by creating a new compensating
journal. Never alter or delete the original.

**Expected behaviour:** - Authorized user requests reversal of an
eligible posted transaction. - A new journal references the original. -
Each original debit becomes a reversal credit; each original credit
becomes a reversal debit, for the same ledger account and amount. -
Original journal and entries remain unchanged. - Duplicate reversal is
prevented. - Reversal and account balance effects are atomic. - Retry is
idempotent. - Authorization is checked against the original transaction
and involved accounts. - History/detail clearly show original and
reversal relationship.

**Implemented decisions:** Only the original transaction creator may
reverse it. All customer accounts involved must still be active, and a
reversal is rejected atomically if it would make an account balance
negative. Reversals are immediate, do not require a separate reason, and
use an idempotency key. The API and history expose the original/reversal
relationship.

**Tests:** - Reverse deposit, withdrawal, and transfer. - Original
remains unchanged. - Reversal exactly offsets original entries. -
Duplicate and concurrent attempts create only one effective reversal. -
Unauthorized user cannot reverse. - Failed reversal leaves no partial
changes. - Idempotent retry returns same logical result. - History
exposes the relationship correctly.

**Phase 2 acceptance criteria:** - Reversal is a new balanced
compensating journal. - Original posted records remain immutable. -
Duplicate/concurrent attempts are safe. - Balances reflect the
reversal. - Authorization and idempotency are verified. - UI shows
reversal status, reason, and linked transaction. - Full regression suite
passes.

**Feature 5 deliverables:** New Alembic migration, PostgreSQL trigger
functions, draft-to-posted service lifecycle, real-commit integration
tests, reversal service/API/schema, history/detail changes, reversal UI,
and documentation of ledger invariants.

## Feature 6 --- Account Management Enhancements

**Status:** Completed and merged to `main`.

**Purpose:** Deliver a dedicated account-management experience with
account details and a safe closure workflow, building on the existing
account backend.

**Expected behaviour:** - Dedicated page lists the user's accounts. -
Detail page shows account metadata, status, current balance, and
relevant activity. - User can create accounts and update permitted
metadata. - User can request closure only when eligible. - Backend
explains why closure is blocked. - Closed accounts remain as historical
records but cannot be used for new transactions.

**Requirements:** - Reuse existing APIs and services where possible. -
Backend remains responsible for ownership and business rules. - Never
expose direct balance editing. - Confirm consequential closure
actions. - Handle loading, empty, validation, success, and error
states. - Add account-scoped activity API only if existing API cannot
safely support the UI.

**Implemented decisions:** Account names are editable. Closure requires
a 5–500 character reason and a zero balance; closure is permanent, and
closed accounts remain available as historical records. Account detail
includes activity and statement export.

**Acceptance criteria:** - Users manage multiple accounts in one area. -
Only owned accounts are visible/actionable. - Details match backend
data. - Non-zero-balance closure is rejected. - Closed accounts cannot
be used where business rules prohibit it. - UI is responsive and handles
all relevant states. - Ownership and closure rules have tests.

**Deliverables:** Accounts page, account detail, create/edit/close
flows, API additions if needed, tests, navigation updates.

## Feature 7 --- Spending Analytics & Financial Insights

**Status:** Completed and merged to `main`.

**Purpose:** Help users understand financial activity through accurate
summaries, trends, and visual reports.

**Expected behaviour:** - User selects a date range and optionally an
account. - Dashboard shows money-in, money-out, and net movement. -
Trends can be viewed by week/month. - User can inspect underlying
transactions behind an aggregate. - Empty periods are represented
honestly.

**Implemented metrics:** Money-in, money-out, net movement,
period-over-period comparison, transaction-type distribution, largest
transactions, and weekly/monthly trends. Transfers are reported
separately, not misclassified as income or spending. No historical
account-balance trend is inferred from current balances.

**Implemented rules:** Analytics use `Asia/Kolkata` calendar boundaries,
exact decimal arithmetic, and separate totals per currency. Reversals
affect the period in which they are posted; transfers do not affect
money-in/out or net movement.

**Acceptance criteria:** - Metrics match independently calculated test
fixtures. - Transfers are not double-counted as income/expense. -
Reversals are represented consistently. - Date/account filters work. -
User isolation is enforced. - Currency rules prevent invalid
aggregation. - Charts handle empty and large result sets. - Tests cover
calculations, boundaries, reversal effects, and authorization.

**Deliverables:** Analytics query/service/API, Recharts UI, filters,
drill-down links, calculation documentation and tests.

## Feature 8 --- Redis Caching

**Status:** Completed and merged to `main` in PR #18. This PR combined
caching, background jobs, and observability.

**Implemented:** Versioned, user- and query-scoped analytics cache keys;
Decimal-safe serialization; bounded TTL; invalidation after successful
account and transaction writes; and PostgreSQL fallback when Redis is
unavailable. PostgreSQL remains the source of truth.

**Purpose:** Reduce repeated database work and improve selected read
performance without compromising financial correctness or leaking
private data.

**Expected behaviour:** - Cache selected read-heavy responses or derived
data. - Cache keys include user identity and relevant query
parameters. - Relevant writes invalidate or refresh affected keys. -
PostgreSQL remains source of truth. - Redis outage falls back to
PostgreSQL for critical flows.

**Implemented cache target:** Selected analytics responses. Other
candidate targets remain out of scope until measured and justified.

**Requirements:** - Define key naming/versioning and TTLs. - Scope
private keys by user. - Invalidate after successful database commit. -
Preserve decimal precision in serialization. - Add timeouts and graceful
fallback. - Do not cache mutable balances/transaction state without an
explicit consistency plan. - Consider stampede protection only if
justified by measurement.

**Acceptance criteria:** - Cached and uncached responses are
equivalent. - No cross-user cache leakage. - Writes invalidate relevant
entries. - Redis outage does not break ledger writes. -
Hit/miss/expiry/invalidation/failure tests pass. - Before/after
performance measurements are documented.

**Deliverables:** Redis configuration/service, key conventions, selected
endpoint integration, tests, performance comparison.

## Feature 8 component --- Celery Background Processing

**Status:** Completed and merged in PR #18 with the other Feature 8
components.

**Implemented:** Durable PostgreSQL statement-export jobs with
idempotent submission and scoped status/list/download APIs; Celery
worker and scheduler; bounded retries and recovery; shared artifact
storage; and seven-day PDF retention. The existing synchronous statement
route remains available.

**Purpose:** Move long-running, retryable, or scheduled work out of
synchronous API requests.

**Candidate jobs:** Account statement/export generation, notifications,
scheduled analytics snapshots, periodic reconciliation checks, and
long-running AI tasks.

**Expected behaviour:** - API validates and records the request, then
enqueues a job. - Client receives a task identifier/status. - Worker
processes independently. - Job can succeed, fail, retry, and be
inspected. - Retrying cannot duplicate a business side effect.

**Requirements:** - Configure Celery and Redis broker/result backend
deliberately. - Keep tasks separate from route handlers. - Make
retryable tasks idempotent. - Use bounded retries, backoff, and
timeouts. - Store durable job status in PostgreSQL when user-visible
status matters. - Avoid secrets in task payloads. - Handle worker
shutdown and failures. - Never retry an unrequested money movement.

**Acceptance criteria:** - Job can be enqueued and processed. -
Success/failure is visible to caller. - Retry is bounded and tested. -
Duplicate delivery does not duplicate effects. - Worker outage does not
corrupt API/database state. - Job execution is traceable.

**Deliverables:** Celery app/worker, task modules, durable status
API/model if needed, Compose worker service, tests and runbook.

## Feature 8 component --- Monitoring & Observability

**Status:** Completed and merged in PR #18 with the other Feature 8
components.

**Implemented:** Request IDs and structured logs, sanitized validation
and internal-error responses, liveness and dependency readiness checks,
Prometheus metrics, and optional bearer-token protection for `/metrics`.
Metrics remain disabled when no token is configured; configured tokens
must be at least 32 characters.

**Purpose:** Make application health and failures diagnosable across
API, database, Redis, and background workers.

**Expected operator questions:** - Is the API running and can it reach
dependencies? - Which routes are slow or failing? - What errors occur
and how frequently? - Are jobs queued, delayed, retrying, or failing? -
Can a request be traced through logs and workers?

**Requirements:** - Structured logs and correlation/request IDs. -
Centralized exception handling with safe client responses. - Separate
liveness and readiness checks where appropriate. - Metrics for request
count, latency, error rate, database, cache, and worker activity. -
Redact passwords, tokens, secrets, and unnecessary personal/financial
data. - Configure retention and access controls. - Set thresholds based
on measured behaviour.

**Acceptance criteria:** - Health/readiness accurately report required
dependencies. - Logs include useful correlation context. - Sensitive
values are redacted. - Basic API and worker metrics are inspectable. - A
deliberately induced dependency/job failure can be diagnosed. -
Monitoring endpoints are not publicly exposed without protection.

**Deliverables:** Logging conventions/middleware, health checks,
metrics, dashboards as selected, worker monitoring, troubleshooting
runbook.

### Feature 8 verification

- Backend: 149 tests passed; total coverage 90.63% (90% minimum).
- Ruff and Mypy passed; Mypy reported no issues in 59 source files.
- Frontend: 10 tests passed; ESLint and production Vite build passed.
- Docker Compose configuration validated. Test database is at Alembic
  revision `2482b924aa4c`; `alembic check` found no new operations.
- Live API/worker verification covered readiness, queued-to-completed
  export, idempotent resubmission, listing, PDF download, and metrics
  disabled by default. A browser walkthrough also completed registration,
  sign-in, account creation, export generation, and the download action.
- The generated PDF was verified in the isolated test environment; the
  temporary browser-test user, account, job, and artifact were removed.
- An eight-request local analytics comparison measured 32.76 ms uncached
  median versus 14.45 ms cached median (55.9% lower). This is an
  indicative result from an empty synthetic user on the isolated test DB,
  not a production benchmark.
- Feature 8 was merged to `main` in PR #18. The local results above
  document additional checks.

## Feature 9 --- AI Financial Assistant

**Status:** Implementation completed locally on
`Feature-9/ai-financial-assistant`; live browser/API verification remains
pending because the local Docker engine was unavailable during verification.

**Implementation decision:** Use the Apache-2.0 SmolLM2-135M-Instruct
model through Transformers.js in a browser worker. After authentication, the
browser starts the one-time model download in the background so it can be
ready before the Assistant page is opened. Inference and financial context
remain in the browser; no hosted inference API or API key is used.

**Purpose:** Let a user ask natural-language questions about their own
FinLedger activity, with answers grounded in authorized application
data.

**Supported question types:** Summarize activity for a selected date
range/account, compare money-in/out/net movement with the previous
period, and summarize transfer volume or transaction-type totals.

**Behaviour and architecture:** - Authenticate the user through the
existing API before retrieving personal data. - Reuse the authorized
analytics endpoint for monetary facts. - Do not ask the LLM to calculate
authoritative balances. - Pass only aggregate totals and transaction-type
counts to the model; exclude transaction descriptions and identifiers. -
Display exact verified figures separately from generated text. - State
when data is missing or ambiguous.

**Safety boundaries:** - Read-only; no deposit, withdrawal, transfer, or
reversal tools. - No guaranteed returns or licensed financial advice. -
Financial data and questions stay in the browser; only public model
weights are downloaded. - Cap question and output lengths. - Do not
store prompts or generated answers.

**Evaluation:** - Verify only authorized analytics are used. - Test
aggregate-only prompts, exact Decimal formatting, empty data, and
deterministic fallback. - Confirm no transaction descriptions enter
model context and no financial write tools are available. - Verify
model-load failure is clearly shown.

**Acceptance criteria:** - Monetary facts come from the authenticated
analytics API and remain visible as verified figures. - Account
authorization is enforced by the existing API. - The assistant cannot
perform financial writes. - Model failure falls back to a deterministic
summary. - The UI explains local inference and model download. - No
financial context is sent to Hugging Face.

**Deliverables:** Assistant API/UI, authorized query/tool layer,
prompt/output policies, evaluation set/harness, privacy and limitation
documentation.

### Feature 9 verification

- The assistant screen, protected route, navigation entry, aggregate-only
  prompt builder, local browser worker, deterministic fallback, and verified
  figures panel are implemented. It reuses `GET /api/v1/analytics/overview`;
  no financial write route, backend AI endpoint, or database migration was
  introduced.
- The prompt contains only selected-period aggregate totals and transaction
  type counts. Transaction descriptions, references, identifiers, and largest
  transaction records are excluded. Questions are capped at 500 characters;
  generated output is capped at 1,200 characters.
- Model preparation begins after login or session restoration. If a user opens
  the Assistant before the browser cache is ready, the page shows download
  progress and an automatically rotating feature-tip carousel. Completed
  summaries are scrolled into view automatically.
- Frontend verification on 16 December 2026: `npm.cmd test` passed (16 tests),
  `npm.cmd run lint` passed, and `npm.cmd run build` passed. Tests cover
  aggregate-only context, blank/overlong questions, Decimal-safe verified
  fallback formatting, and empty activity.
- A live browser/API walkthrough, including the first Hugging Face model
  download, was not run: the Docker engine was inaccessible in this
  environment. The UI visibly falls back to the deterministic verified
  summary when local model loading or inference fails.

## Feature 10 --- Production Readiness

**Status:** Planned.

**Purpose:** Prepare a controlled production-style deployment with
repeatable builds, safe configuration, reliable migrations, security
controls, operations, and recovery procedures.

### Security

-   Secrets externalized and never committed.
-   Review password hashing, token settings, CORS, trusted hosts, HTTPS,
    and cookie/token strategy.
-   Test authorization for all user-owned resources.
-   Consider rate limits and abuse protection.
-   Scan/update dependencies through a controlled process.
-   Database app role follows least privilege and does not own schema
    objects or have unnecessary DDL/TRUNCATE privileges.
-   No stack traces or secrets in client errors.

### Database and financial integrity

-   Configure PostgreSQL backups and test restore.
-   Document migration upgrade/rollback.
-   Verify ledger invariants and reversals with integration tests.
-   Review connection pool and transaction timeouts.
-   Document data retention and audit needs.
-   Never bypass ledger immutability in production cleanup.

### Performance and resilience

-   Establish latency/load baseline.
-   Test critical paths under realistic concurrency.
-   Review query plans and indexes.
-   Configure timeouts and graceful dependency failure.
-   Ensure background jobs are retry-safe.
-   Define resource limits and worker concurrency.

### Delivery and operations

-   CI runs lint, type checks, tests, and build.
-   Deployment is repeatable.
-   Startup validates required configuration.
-   Review Nginx/reverse proxy and HTTPS.
-   Integrate health checks.
-   Document rollback and incident response.

### Documentation

-   Architecture and request/data flow.
-   Local setup and environment variable reference (without secrets).
-   API examples.
-   Migration and backup/restore guide.
-   Deployment guide.
-   Troubleshooting/incident runbooks.
-   Known limitations and non-goals.

**Acceptance criteria:** - Clean environment can be deployed from
documented steps. - CI passes. - Secrets are absent from
repository/build artifacts. - Backup and restore are exercised. -
Migration/rollback plan is reviewed. - Critical authorization and ledger
tests pass. - Performance results are documented. - Monitoring and
alerting work. - Security findings are resolved or explicitly
accepted. - Release checklist and rollback plan exist.

**Deliverables:** Production configuration, deployment workflow,
security/dependency review, backup/restore and migration runbooks,
performance results, operational documentation.

------------------------------------------------------------------------

# 5. Cross-feature engineering standards

## API

-   Consistent route naming and HTTP semantics.
-   Pydantic request/response schemas separate from ORM models.
-   Predictable error responses and appropriate status codes.
-   Backend authentication and authorization for every private resource.
-   Pagination for potentially large collections.
-   No internal database details in public errors.
-   API routes remain under `/api/v1`.

## Database and migrations

-   Use SQLAlchemy 2.0 patterns consistently.
-   Use Alembic for schema changes.
-   Do not rewrite applied historical migrations; add a new migration.
-   Review autogenerated migrations before applying.
-   Preserve existing valid data.
-   Add constraints/indexes for actual invariants and query patterns.
-   Avoid destructive changes without a data migration and recovery
    plan.

## Financial data

-   Python `Decimal`, PostgreSQL `NUMERIC`.
-   Never use float for monetary calculations.
-   Ledger entries are the accounting record.
-   Never mutate posted financial history.
-   Correct posted activity through compensating transactions.
-   Financial writes are atomic and protected against races.
-   Use idempotency for retryable money movement.
-   Do not aggregate currencies without a conversion policy.

## Security

-   Authenticate private requests and authorize each resource
    server-side.
-   Scope every financial query by authenticated user.
-   Never trust client-supplied ownership.
-   Do not log passwords, tokens, secrets, or unnecessary financial
    details.
-   Treat AI input and retrieved content as untrusted.

## Frontend

Every data-driven screen handles initial loading, empty state, success,
validation errors, authorization errors, network/server failures, and
safe retry where appropriate. Prevent duplicate submissions for
financial actions. Use TanStack Query for server state according to
existing patterns. The browser is not the source of truth for financial
calculations.

## Testing

-   Unit tests: pure business rules and helpers.
-   Repository tests: query, filtering, ownership, persistence.
-   API integration: auth, authorization, request/response, database
    behaviour.
-   Concurrency tests: independent database sessions for race-sensitive
    flows.
-   Migration tests: upgrade, data preservation, downgrade.
-   Frontend tests: form and state behaviour.
-   End-to-end tests: critical user workflows.

For PostgreSQL trigger semantics, use real PostgreSQL integration tests;
SQLite/mocks are not substitutes.

## Quality gates

Backend commands, run from `backend`:

``` cmd
ruff check .
mypy app
pytest -q --cov=app --cov-report=term-missing
```

Frontend commands, run from `frontend` according to actual package
scripts:

``` cmd
npm run lint
npm run build
```

Maintain the configured 90% coverage threshold unless explicitly
changed. Never claim a command passed without its output.

------------------------------------------------------------------------

# 6. Definition of Done

A feature is complete only when all applicable conditions are met:

-   [ ] Scope and business rules implemented as agreed.
-   [ ] Server-side validation and authorization enforced.
-   [ ] Database changes migrated and reviewed.
-   [ ] Happy paths work.
-   [ ] Validation and failure paths work.
-   [ ] Relevant concurrency/idempotency risks are tested.
-   [ ] Automated tests pass.
-   [ ] Lint/type/build checks pass.
-   [ ] Frontend integrated where in scope.
-   [ ] Loading, empty, success, and error states handled.
-   [ ] No known critical regression remains.
-   [ ] Documentation updated.
-   [ ] Git changes reviewed and committed.
-   [ ] Roadmap status updated from evidence.

------------------------------------------------------------------------

# 7. Current development handoff

Latest state verified on 16 December 2026:

-   Repository: `D:\Switch-Resume-Projects\FinLedger`
-   Branch: `Feature-9/ai-financial-assistant`, created from merged `main`.
-   Features 5–8 are merged to `main`; Feature 9 implementation is complete
    locally and awaits a live browser/API verification.
-   No database migration is planned for the local browser model approach.
-   Frontend tests, lint, and production build passed for Feature 9. Docker
    access was unavailable for the live browser/API/model-download walkthrough.

The next step after Feature 9 acceptance is Feature 10 Production Readiness.

------------------------------------------------------------------------

# 8. Decisions register

  -------------------------------------------------------------------------
  Topic                   Current decision          Status
  ----------------------- ------------------------- -----------------------
  Frontend language       JavaScript, not           Confirmed
                          TypeScript                

  Backend                 FastAPI layered           Established
                          application               

  Database                PostgreSQL 17             Established

  ORM                     SQLAlchemy 2.0 Async      Established

  Money                   `Decimal` /               Confirmed
                          `NUMERIC(15,2)`           

  Ledger tables           `ledger_accounts`,        Implemented
                          `journal_transactions`,   
                          `ledger_entries`          

  System clearing         `SYS-CASH-INR`, no fake   Implemented
                          user                      

  Ledger source of truth  Ledger entries; no        Confirmed
                          duplicate running balance 
                          on ledger accounts        

  Posted correction       Compensating reversal,    Feature 5 design
                          not mutation              

  Cache authority         PostgreSQL remains source Implemented
                          of truth                  

  AI financial actions    Read-only by default; no  Feature 9 principle
                          money-movement tools      

  Deployment target       To select in Feature 10   Open

  AI provider/model       SmolLM2-135M-Instruct,    Confirmed
                          local browser inference

  Analytics definitions   Currency-separated totals, Implemented
                          transfers separate, reversals
                          posted in their own period

  Reversal                Finalize before Feature 5 Open
  authorization/funds     Phase 2                   
  policy                                            
  -------------------------------------------------------------------------

Record decisions when they are made. Do not silently turn an open
question into a fixed requirement.

------------------------------------------------------------------------

# 9. Scope discipline

-   Do not start the next feature until the current feature is accepted.
-   Stabilize transaction/reversal semantics before analytics.
-   Define cacheability and invalidation before caching.
-   Use Celery only for work that benefits from asynchronous execution.
-   Define authorization, grounding, privacy, and evaluation before AI
    integration.
-   Do not call the application production-ready merely because it runs
    in Docker.
-   Keep unrelated refactors out of feature branches.
-   Implement directly and collaboratively; do not delegate project
    coding to Cursor or Copilot.
-   When requirements are undecided, record the open decision instead of
    inventing a final specification.

**End of roadmap.**
