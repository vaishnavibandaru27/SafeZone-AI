# SafeZone AI — Independent Verification & Test Results

All checks below were executed on the isolated clean release copy (`test_run`) inside a fresh Python 3.15.0 virtual environment (`.venv`).

---

## 1. Fresh Environment Dependency Installation
- `python -m venv .venv` and `.venv\Scripts\python.exe -m pip install -r requirements.txt`: **Exited 0** (`Flask 3.1.3`, `Flask-Limiter 4.1.1`, `flask-cors 6.0.5`, `Gunicorn 23.0.0`, `PyMySQL 1.2.4`, `Werkzeug 3.1.9`, `cryptography 51.0.0`, `python-dotenv 1.2.4`, `pandas 3.1.2`, `numpy 2.5.5`, `scikit-learn 1.9.1`, `joblib 1.6.0`, `tzdata 2026.6`, `pytest 9.2.0`).
- `.venv\Scripts\python.exe -m pip check`: **`No broken requirements found.`**

---

## 2. Missing-Dataset Error Handling Verification (Pre-Install)
Before installing `SafeZone_Processed_Datasets.zip`, verified clear, actionable error responses:
- `python -m scripts.install_datasets --verify-only`: Printed `[FAIL] ... MISSING` for all 5 `.db` files and instructions to obtain `SafeZone_Processed_Datasets.zip`.
- `GET /api/routes/routing-status`: Returned `200`, `road_database_present: false`.
- `POST /api/routes/facilities`: Returned `503` (`"Offline infrastructure database is missing. Run 'python -m scripts.install_datasets' to install processed geographical databases."`).
- `POST /api/routes/safe-route` (`offline_research`): Returned `503` (`"Offline road_network.db is missing. Run \"python -m scripts.install_datasets\" to install processed geographical databases."`).
- `POST /api/check-safety`: Returned `200` with `location_context.status = "unavailable"`.

---

## 3. Automated Dataset Installation & Integrity Verification
Command: `.venv\Scripts\python.exe -m scripts.install_datasets --archive ..\release_assets\SafeZone_Processed_Datasets.zip`
- `infrastructure.db`: **[OK]** SHA-256 verified, SQLite integrity ok (`91,264 rows in infrastructure`)
- `route_context.db`: **[OK]** SHA-256 verified, SQLite integrity ok (`455,087 rows in context`)
- `road_network.db`: **[OK]** SHA-256 verified, SQLite integrity ok (`910,322 rows in segments`)
- `population.db`: **[OK]** SHA-256 verified, SQLite integrity ok (`823,382 rows in population`)
- `illumination.db`: **[OK]** SHA-256 verified, SQLite integrity ok (`33,350 rows in illumination`)

---

## 4. Automated Regression Test Suites

| Command | Scope | Result |
|---|---|---|
| `.venv\Scripts\python.exe -m scripts.verify_release` | 8 core release suites (`test_infrastructure_offline`, `test_local_facilities`, `test_route_infrastructure`, `test_route_context`, `test_public_analytics`, `test_release_data`, `test_security_integration`, `test_public_demo`) | **Passed** (`Failed suites: none`, 67 tests OK) |
| `.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_hardening_offline.py --ignore=tests/test_all.py` | All V2/V3 routing, WorldPop, VIIRS, Chennai coverage, diversity, weighted routing, security & web integration tests | **180 passed, 7 subtests passed** in 7.29s |
| `python -m pytest -v tests/test_hardening_offline.py` *(host Python 3.15.0)* | Offline ML feature engineering & hardening checks (`pandas` dependency) | **7 passed** in 1.00s |

**Environment Note (Windows Application Control):** Running `pytest` unfiltered inside `.venv` hit `ImportError: DLL load failed while importing ccalendar: An Application Control policy has blocked this file` when `tests/test_hardening_offline.py` imported newly downloaded `pandas` `.pyd` binaries. Flask runtime and all 180 V2/V3 runtime tests do not import `pandas` and executed cleanly inside `.venv`. `tests/test_all.py` remains intentionally skipped unless explicitly opted in with `RUN_LEGACY_TESTS=1` and `legacy_test.db`.

---

## 5. Live Flask Server & Browser Verification
Tested live Flask app started from `.venv\Scripts\python.exe` with `SAFEZONE_OFFLINE_RESEARCH=1`:
1. `GET /` -> HTTP `200` (homepage rendered with Leaflet tiles and V2.2 gauge).
2. `GET /api/health` -> HTTP `200` (`status: "healthy"`, `database_engine: "SQLITE"`, `model_loaded: false`, `risk_status: "data_insufficient"`).
3. `GET /api/routes/routing-status` -> HTTP `200` (`offline_enabled: true`, `road_database_present: true`, `supported_modes: ["driving", "walking", "cycling"]`).
4. `POST /api/check-safety` (Nungambakkam night `13.06184, 80.25449`) -> HTTP `200` (`v2.status: "mapped_evidence"`, `v2.index: 30.3`, `population: "available"`, `viirs: "available"`).
5. `POST /api/routes/facilities` (`13.06184, 80.25449`, 5 km) -> HTTP `200` (`Clinic: 115, Fire station: 7, Hospital: 293, Police station: 45`).
6. `POST /api/routes/safe-route` (`13.0827, 80.2707` -> `13.0600, 80.2500`, `offline_research`, `night`):
   - `driving`: HTTP `200`, `3` routes generated and rendered on Leaflet map (`6.154 km`, `7.331 km`, `7.522 km`).
   - `walking`: HTTP `200`, `5` routes generated.
   - `cycling`: HTTP `200`, `2` routes generated.
7. Security & Auth Checks:
   - `POST /api/check-safety` without `X-CSRF-Token` -> HTTP `403`.
   - `POST /api/register` -> HTTP `201`, `GET /api/user` -> `authenticated: true`.
   - `GET /api/admin/statistics` as regular user -> HTTP `403`.
   - `POST /api/logout` -> HTTP `200`, `GET /api/user` -> `authenticated: false`.
8. Browser UI Verification (`1280x850`): Verified rendered Nungambakkam V2.2 assessment, Leaflet street map, Offline V3 route polylines & side-by-side comparison cards, and clean `/login` page without embedded credentials.
