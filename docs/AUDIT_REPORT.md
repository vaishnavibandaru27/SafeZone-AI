# Women Safety platform — hardening pass and audit
Date: 2026-11-27. Status: partial engineering upgrade, NOT production-approved. Original uploaded archive untouched.

## Audit register
| Severity | Original issue | Remediation status |
|---|---|---|
| Critical | Seven admin API handlers lacked admin authorization; reporter emails and SOS coordinates exposed | Admin decorators added; server DB role lookup. Runtime tests blocked. |
| Critical | Default Flask signing secret in source/history | Replaced with environment secret and random local fallback. Rotate any deployed key. Production entropy enforcement limited to length; use generated value. |
| Critical | Default seeded administrator password | Automatic account seeding removed, provisioning command added. Existing database accounts unchanged; rotate or disable all seeded accounts before use. |
| Critical (safety) | Simulated routes and artificial reduction of risk scores; fake lighting/footfall claims | OSRM adapter replaces route simulation. Unknown risk, real provider distance/duration. Mock tests passed; live route and browser tests pending. |
| High | Synthetic Delhi data and feature-derived labels passed off as safety prediction | Live ML and synthetic incident/zone maps disabled. Artifacts preserved; no new real-world model. |
| High | SOS Delhi fallback on GPS failure | Removed. No send on GPS failure; direct emergency call warning. Manual SOS entry not implemented. |
| High | Simulated notification shown as delivered; PII in logs | Simulation marked not sent; removed PII logs; SMTP acceptance explicitly unconfirmed. Real provider untested. |
| High | Debug enabled and unrestricted credentialed CORS | Debug disabled; explicit origin allowlist. CORS preflight not tested. |
| High | Missing CSRF protection, no revocation registry | Session-bound token and shared JS fetch wrapper; DB token-hash registry, expiration and logout revocation. Integration tests pending. |
| High | Unsafe template interpolation / inline JS handlers | Escaped many known data sinks, removed contact-name inline JS arguments. CSP baseline includes unsafe-inline due to legacy architecture; full DOM XSS audit and browser checks pending. |
| High | Unprotected private dashboard pages and broad static root | Explicit routes; protected dashboard/contacts/report/admin. Static assets scoped to CSS/JS. Runtime verification pending. |
| Medium | 6-character password and missing request limits | 12–128 registration password, Flask-Limiter configured, JSON/type checks and body cap. Verify runtime and shared rate-limit storage. |
| Medium | MySQL failure silently fell back to SQLite; SQLite FKs not enforced | Explicit engine, removed runtime fallback, enabled foreign keys. Production refuses SQLite/fallback. MySQL runtime not verified; TLS configuration outstanding. |
| Medium | Contact update lacked same validation as create | Both validated; owner predicates on write/delete. IDOR test still required. |
| Medium | Invalid coordinates and dates; UTC interpreted as local | Boolean coordinate rejection, bounded radii, Chennai timezone conversion, date validation. Other edge cases remain. |
| Medium | Unverified hardcoded police directory | Removed from live service. Facility import not completed. |
| Medium | Duplicate SOS requests | Basic IP limit configured; durable idempotency, verified contact consent, retries and delivery webhooks remain incomplete. |
| Medium | No reproducible pinned dependency lock | Added needed Flask-Limiter and Gunicorn bounds; no vulnerability scan or lock possible. Existing broad bounds remain. |
| Low | Private diagnostic script prints user emails | Excluded from distributed public-source ZIP; remains intact in original archive. |
| Informational | Duplicate UI implementations and embedded scripts | Existing source preserved; SOC public entry redirected to main map until independent review. No CSS redesign. |

## Git and secrets
Targeted scan across five reachable commits: 45 file/category/commit matches for known signing secret and seeded passwords. See GIT_SECRET_FINDINGS.json for exact commit and file evidence without values. This is NOT a comprehensive Gitleaks scan. No .env tracked in reachable history discovered (only .env.example); no rewrite or push. Rotate Flask signing key and seeded admin/demo passwords immediately, invalidate old sessions, review all other account credentials. If published, coordinate history rewrite only after rotation and explicit authorization. Do not publish original history or private database.

## Data integrity / preservation
Original SQLite database: 8 users, 750 incidents, 5 zones, 3 contacts, 5 SOS alerts, 8 reports, 3 model evaluations. PRAGMA integrity_check = ok; foreign_key_check = 0 rows. No original database writes, deletions or migrations performed. Code archive excludes private DB, Git internals, diagnostics and caches, not deleted from source archive. Existing DB copy must be backed up and migrated using documented steps; test data retained in original. Model and synthetic CSV preserved. No actual account details or secrets included in this report.

## Location and routing
Chennai map center is a display default only on main map; selected point or GPS required for main evaluation and origin sync. Removed initial fake route requests, blank route form defaults, manual coordinate parsing and optional geocoding with user selection. Geocoding provider disabled until configured. OSRM response maps lon/lat to Leaflet lat/lon. Road distance and duration come from provider; up to three alternatives. No fallback synthetic road path. No safety ranking, no walking claim for car routes. Some legacy page defaults remain display-only; cross-page GPS handling and accuracy indicator need further work. Route snapping, live routing, mobile layout, overlapping request races and provider privacy controls still need validation.

## ML and external sources
See CHENNAI_DATA_REGISTER.md. Existing 750 records synthetic; no external raw dataset ingested. Existing train pipeline has target leakage; offline research only with explicit opt-in. No models retrained, no new accuracy/precision/recall/F1 or confusion matrix claimed. Existing artifacts and metrics are historical synthetic benchmarks. Haversine numerical clipping, invalid severity/date handling and past-only recent counts adjusted; existing artifacts no longer suitable for these changed features. Model selection with independent holdout, temporal feature filtering, coverage and calibration remain pending.

## Verification
- Python compileall: successful for backend, ML, database, tests, scripts.
- Node --check: successful for all external JS files; inline browser scripts and rendering not executed.
- Offline unittest suite: 7 passed, 0 failed, uses mocked provider and existing synthetic CSV. See TEST_RESULTS.txt.
- Existing unittest suite: attempted, failed to import Flask; no functional tests executed. Existing expectations incompatible with corrected safety behavior; legacy suite retained and gated. Six new Flask tests authored but not run.
- Dependency install failed (package index unavailable / no distribution found). Flask, PyMySQL, Flask-Limiter, Gunicorn, Bandit and pip-audit not present. No vulnerability scan, browser or deployment test completed. Targeted regex scan is not a replacement for Gitleaks.
- No production services tested, no Git history rewritten, no external notifications sent.

## Deployment and outstanding gates
See RUN_AND_DEPLOY.md. Free-tier deployment is not ready: persistent database and TLS, proxy-aware/shared rate limiting, session/CSRF integration testing, CSP/XSS completion, real geospatial data, real provider tests, SOS delivery and consent, dependency scan and version lock, browser/accessibility testing, monitoring and privacy/retention policy required. Supabase PostgreSQL adapter/migration not implemented. Render free services sleep, have ephemeral disks and block SMTP ports; not suitable for a dependable emergency service. Production release must remain blocked until the gates are resolved. No certification or guarantee of safety.

## File changes relative to uploaded archive

### Modified
- `.env.example`
- `.gitignore`
- `README.md`
- `backend/app.py`
- `backend/config.py`
- `backend/database.py`
- `backend/routes/admin_routes.py`
- `backend/routes/auth_routes.py`
- `backend/routes/contact_routes.py`
- `backend/routes/incident_routes.py`
- `backend/routes/route_routes.py`
- `backend/routes/safety_routes.py`
- `backend/routes/sos_routes.py`
- `backend/services/geospatial_service.py`
- `backend/services/ml_service.py`
- `backend/services/notification_service.py`
- `backend/services/routing_service.py`
- `backend/utils/security.py`
- `database/init_db.py`
- `database/schema.sql`
- `frontend/admin.html`
- `frontend/contacts.html`
- `frontend/dashboard.html`
- `frontend/index.html`
- `frontend/js/admin.js`
- `frontend/js/auth.js`
- `frontend/js/contacts.js`
- `frontend/js/dashboard.js`
- `frontend/js/map.js`
- `frontend/js/report.js`
- `frontend/js/unified_app.js`
- `frontend/login.html`
- `frontend/map.html`
- `frontend/register.html`
- `frontend/report.html`
- `frontend/safelane_soc.html`
- `ml/feature_engineering.py`
- `ml/preprocessing.py`
- `ml/train.py`
- `requirements.txt`
- `tests/test_all.py`

### Created
- `backend/services/geocoding_service.py`
- `backend/utils/session_store.py`
- `docs/CHENNAI_DATA_REGISTER.md`
- `docs/GIT_SECRET_FINDINGS.json`
- `docs/RUN_AND_DEPLOY.md`
- `frontend/js/security.js`
- `scripts/provision_admin.py`
- `tests/test_hardening_offline.py`
- `tests/test_security_integration.py`
- `docs/AUDIT_REPORT.md`
- `docs/TEST_RESULTS.txt`

### Removed from original working files
None. Packaging exclusions described above.
