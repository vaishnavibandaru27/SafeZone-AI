# SafeZone AI — Installation, Operations & Deployment Guide

**Academic prototype only. Not an emergency dispatch service and not certified for safety-critical production.**

---

## 1. Python Environments

- **Primary Application Environment (Python 3.15 / 3.11+):**
  Used to run Flask (`backend.app`), automated tests (`pytest`, `unittest`), and pure-Python OSM routing (`offline_routing.py`, `weighted_routing.py`).
  ```powershell
  python -m pip install -r requirements.txt
  ```
- **Geospatial Raster Environment (`.venv_geo`, Python 3.12):**
  Contains `rasterio` and `numpy` for preprocessing `ind_pop_2025_CN_100m_R2025A_v1.tif` and VIIRS 2024 GeoTIFF files into `population.db` and `illumination.db` (`prepare_population.py`, `prepare_illumination.py`).
  *Note:* Compiled `osmium` is blocked by Windows Application Control on this host; `prepare_road_network.py` uses a pure-Python PBF parser instead and does not require `osmium`.

---

## 2. Environment Variables (`.env`)

Copy `.env.example` to `.env` and configure:
- `APP_ENV=development` (or `production` for hosted deployment)
- `SECRET_KEY` — 64-hex-character random key (`python -c "import secrets; print(secrets.token_hex(32))"`)
- `DB_ENGINE=sqlite` (local development) or `mysql` (hosted persistent account database)
- `SAFEZONE_OFFLINE_RESEARCH=1` — enables local-only (`127.0.0.1` / `::1`) Offline V3 routing preview on the website
- `ROUTING_URL=https://router.project-osrm.org/route/v1/driving` — optional external OSRM driving provider
- `ROUTING_MODE=driving`
- `GEOCODING_URL` — optional permitted Nominatim search endpoint (biased to Chennai bounds)
- `PUBLIC_DEMO=False` (set `True` for hosted academic demo to block account/SOS/reporting DB access)
- `SIMULATE_NOTIFICATIONS=True`

---

## 3. Database Locations & Verification

- Processed runtime databases (required locally for full V2.2 + V3):
  - `datasets/infrastructure/processed/infrastructure.db` (16.96 MiB, 91,264 rows)
  - `datasets/infrastructure/processed/route_context.db` (35.16 MiB, 455,087 rows)
  - `datasets/infrastructure/processed/road_network.db` (129.93 MiB, 823,719 nodes, 177,140 ways, 910,322 segments, 277 restrictions)
  - `datasets/environment/processed/population.db` (17.16 MiB, 823,382 cells)
  - `datasets/environment/processed/illumination.db` (0.78 MiB, 33,350 cells)
- Application SQLite database (local auth/contacts/reports):
  - `database/womens_safety.db` (never commit or upload to public repos)

---

## 4. Chennai Coverage & Methodology

- **Coverage Region:** `12.75–13.35 N, 79.95–80.40 E` (broad Chennai study-region extraction rectangle, distinct from official Greater Chennai Corporation municipal limits). Outside coordinates (e.g., Rajahmundry `16.995, 81.783`) are rejected by the route planner and excluded from demo presets.
- **V2.2 Scoring:** Six dimensions (`lighting`, `activity`, `settlement`, `emergency`, `transport`, `pedestrian`) with daytime weights `(10, 25, 10, 15, 15, 25)` and nighttime weights `(30, 25, 5, 15, 10, 15)`. Numerical location/route indices are gated behind `>= 3` detected dimensions and `>= 60%` positive-indicator coverage; insufficient cases display `Insufficient Evidence` without fabrication.
- **V3 Offline Routing (`driving`, `walking`, `cycling`):**
  - Uses A* / Dijkstra with mode-specific road/path access filters, one-way rules (`oneway:foot`, `oneway:bicycle`, vehicle `oneway`), barrier handling, via-node & via-way `no_*` turn restrictions, and edge cost `C = T * (1 + lambda * (1 - S/100))`.
  - Overlap-penalized diversity generates distinct alternatives within 25% extra estimated travel time and `<= 80%` shared road length.
  - Route comparison (`route_comparison_v2.py`) assigns `Infrastructure-preferred` or `Balanced preference` only when utility advantage is `>= 5` points and coverage is comparable.

---

## 5. Verification & Testing

```powershell
python -m pytest -v
python -m scripts.verify_release
python -m pip check
```

Legacy synthetic tests in `tests/test_all.py` remain intentionally skipped unless explicitly opted in with `RUN_LEGACY_TESTS=1` and an isolated `legacy_test.db`.

---

## 6. Free-Tier Deployment (Render)

`render.yaml` deploys the stateless **Public Academic Demo** (`PUBLIC_DEMO=True`):
1. Build public OSM archive locally:
   ```powershell
   python -m scripts.public_data pack
   ```
   This verifies integrity and packages `infrastructure.db` + `route_context.db` into `datasets/public/osm-demo.zip` (~22.5 MiB), excluding raw `.osm.pbf`, global GeoTIFFs, `.env`, and `database/womens_safety.db`.
2. Render build & start commands (configured in `render.yaml`):
   - Build: `pip install -r requirements-runtime.txt && python -m scripts.public_data unpack`
   - Start: `gunicorn --workers 1 --threads 2 --timeout 90 --bind 0.0.0.0:$PORT 'backend.app:create_app()'`
   - Health check: `/api/health`
3. Note: Render free tier has ephemeral disks and no local 130 MiB `road_network.db` unless attached/hosted externally, so hosted public demo uses `ROUTING_URL` (OSRM driving provider) while full Offline V3 (`driving`, `walking`, `cycling`) runs locally with `SAFEZONE_OFFLINE_RESEARCH=1`.
