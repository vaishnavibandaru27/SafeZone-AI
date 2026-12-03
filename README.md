# SafeZone AI — Chennai Safety Awareness & Infrastructure Route Assessment

An academic full-stack geospatial awareness and route-assessment prototype built with **Python/Flask**, **SQLite / MySQL**, **Leaflet.js**, and **Bootstrap 5**. SafeZone AI focuses on the **Chennai study region** (`12.75–13.35° N, 79.95–80.40° E` extraction rectangle; distinct from official Greater Chennai Corporation municipal boundaries) to evaluate mapped street infrastructure, residential population context, and nighttime radiance along locations and routes.

> **Important Safety & Academic Notice:** SafeZone AI's infrastructure indices (`100 - weighted mapped support`) and route comparisons describe **mapped OpenStreetMap & satellite context only**. They are **not** crime predictions, live street-lighting status, real-time pedestrian footfall measurements, or safety guarantees. Missing map records do not establish danger, and mapped features do not guarantee safety. **In an emergency, contact 112 directly.**

---

## Feature Maturity Matrix

| Capability | Status | Scope & Notes |
|---|---|---|
| **Chennai V2.2 MCDA Location & Route Assessment** | **Implemented** | 6-dimension mapped support index with daytime/nighttime weights and strict evidence gates (`>= 3` dimensions, `>= 60%` coverage). |
| **WorldPop 2025 & VIIRS 2024 Context Lookup** | **Implemented** | Offline SQLite regional lookups (no runtime raster dependency); capped residential settlement (60%) and night-only radiance (50%) proxies. |
| **Offline V3 Graph Routing (`driving`, `walking`, `cycling`)** | **Experimental** | Local-only (`127.0.0.1`) A* / Dijkstra search over `road_network.db` with mode access filters, via-node/via-way turn restrictions, and overlap-penalized alternatives. Uses assumed speeds and no live traffic. |
| **External OSRM Driving Route Provider** | **Implemented (Opt-in)** | Explicit HTTPS OSRM endpoint (`ROUTING_URL`) for driving routes; never mislabeled as walking. |
| **Local Facilities Search (`infrastructure.db`)** | **Implemented** | Offline nearest police stations, hospitals, clinics, and fire stations within 3/5/10/20 km. |
| **User Auth, Contacts, Citizen Reports & Admin Portal** | **Implemented (Local)** | Session-bound CSRF, server-side session revocation, scrypt/pbkdf2 hashing, role-based access control, rate limiting, and CSP headers. |
| **Emergency SOS Notification Delivery** | **Simulated / Pending** | Records alerts to DB and formats GPS links; `SIMULATE_NOTIFICATIONS=True` by default. Real SMS/SMTP gateway delivery and verified contact consent are pending. |
| **ML Crime Risk Prediction (`ml/`)** | **Archived / Disabled** | Historical synthetic Delhi benchmark (`2,000` synthetic feature vectors from `750` synthetic rows) retained for academic reference only. Live inference is intentionally disabled due to target leakage and lack of validated Chennai crime data. |
| **Full Multi-User Cloud Deployment** | **Pending** | Hosted `PUBLIC_DEMO=True` mode works statelessly; multi-user hosting requires persistent TLS MySQL, shared Redis rate limiting, and verified emergency delivery. |

---

## Problem Statement & Objectives

### Problem Statement
Personal navigation tools typically optimize exclusively for shortest distance or fastest driving time, ignoring environmental context relevant to pedestrian and commuter awareness—such as street-lighting tags, sidewalk availability, nearby transit stops, emergency facilities, and nighttime commercial activity. At the same time, naive "AI crime prediction" prototypes built on unvalidated or synthetic incident datasets risk misleading users with fabricated risk scores or unsafe routing claims.

### Objectives
1. **Evidence-Based Environmental Assessment:** Replace unvalidated crime-risk claims with a transparent Multi-Criteria Decision Analysis (MCDA) index grounded in verifiable OpenStreetMap infrastructure, WorldPop 2025 population grids, and VIIRS 2024 nighttime radiance.
2. **Honest Missing-Data Handling:** Enforce strict minimum evidence gates (`Insufficient Evidence` / `limited_evidence`) rather than fabricating scores when map data is sparse.
3. **Multi-Modal Infrastructure-Weighted Routing:** Implement A* and Dijkstra graph search over Chennai OSM road/footway/cycleway networks with turn restrictions, access rules, and bounded-detour alternative generation.
4. **Hardened Web Architecture:** Protect user accounts, trusted emergency contacts, and incident reports with CSRF tokens, session revocation, input validation, rate limiting, and strict Content Security Policy headers.

---

## Main Features & Website Screenshots

### 1. Chennai V2.2 Infrastructure Assessment & Live Safety Map
Inspect any point inside the Chennai study region via GPS, map click, coordinate input, or quick reference presets (Chennai Central, Nungambakkam, T. Nagar, Guindy, Adyar, Velachery).

![Chennai V2.2 Location Assessment and Live Map](docs/screenshots/01_chennai_assessment.png)

### 2. Offline V3 Multi-Modal Route Planner (`driving`, `walking`, `cycling`)
Computes fastest and infrastructure-weighted diverse alternatives with color-coded Leaflet polylines and road-node snapping distances.

![Offline V3 Route Polylines on Leaflet Map](docs/screenshots/02_route_map_polylines.png)

### 3. Side-by-Side Route & Environmental Context Comparison
Displays distance, assumed travel time, mapped infrastructure counts (street lamps, police, hospitals, clinics, fire stations, bus stops, railway stations), V2.2 deficit breakdown, WorldPop 2025 neighborhood population, VIIRS 2024 radiance, low-support tail, and utility comparison.

![Side-by-Side Route Comparison Cards](docs/screenshots/03_route_comparison.png)

### 4. Hardened Authentication & Account Portal
Clean sign-in, registration (12–128 character password policy), trusted emergency contacts CRUD, citizen hazard reporting, and administrator moderation portal (with no embedded default passwords).

![SafeZone AI Login Page](docs/screenshots/04_login_page.png)

---

## Technology Stack

- **Backend:** Python 3.11+ (tested on Python 3.15.0), Flask 3.x, Flask-CORS, Flask-Limiter, Gunicorn, Werkzeug Security, PyMySQL, python-dotenv
- **Frontend:** HTML5, Bootstrap 5.3, Bootstrap Icons, Leaflet.js 1.9.4, Chart.js, Vanilla ES6+ JavaScript (`security.js` CSRF transport)
- **Geospatial & Routing Engine:** Pure-Python SQLite spatial indexing, Haversine & local planar projections, A* & Dijkstra shortest-path search (`offline_routing.py`, `weighted_routing.py`)
- **Database:** SQLite 3 (local default with WAL/foreign keys) and MySQL (`database/schema.sql`)
- **ML Research Pipeline (Offline Only):** Scikit-learn, Pandas, NumPy, Joblib

---

## System Architecture

```mermaid
flowchart TB
    User["Web Browser (Leaflet.js + Bootstrap 5 + security.js CSRF)"]
    Flask["Flask App Factory (backend/app.py)<br/>Rate Limiter · Session Store · CSP · Role Guards"]

    subgraph Routes["REST Blueprints (backend/routes/)"]
        SafetyAPI["/api/check-safety<br/>/api/public-analytics"]
        RouteAPI["/api/routes/safe-route<br/>/api/routes/facilities"]
        AuthAPI["/api/register · /api/login<br/>/api/contacts · /api/sos · /api/admin"]
    end

    subgraph Services["Core Engines (backend/services/)"]
        MCDA["V2.2 MCDA Scoring<br/>(route_context.py + context_scoring_v2.py)"]
        V3["Offline V3 A* / Dijkstra<br/>(offline_routing.py + weighted_routing.py)"]
        Comp["Route Comparison V2<br/>(route_comparison_v2.py)"]
        Env["WorldPop & VIIRS Lookups<br/>(population_service.py + illumination_service.py)"]
        Ext["Optional HTTPS OSRM / Nominatim<br/>(routing_service.py + geocoding_service.py)"]
    end

    subgraph Data["SQLite Storage"]
        GeoDB[("Processed Geo DBs<br/>infrastructure.db · route_context.db<br/>road_network.db · population.db · illumination.db")]
        AppDB[("Private App DB<br/>database/womens_safety.db or MySQL")]
    end

    User <-->|HTTPS / JSON + X-CSRF-Token| Flask
    Flask --> Routes
    SafetyAPI --> MCDA
    RouteAPI --> V3
    RouteAPI --> Ext
    V3 --> Comp
    MCDA --> Env
    MCDA --> GeoDB
    V3 --> GeoDB
    AuthAPI --> AppDB
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed component and schema breakdowns.

---

## Data Sources & Processed Databases

Five preprocessed regional SQLite databases power SafeZone AI offline:

| Database | Source Dataset | Reference Date | Records | Size | Licence |
|---|---|---|---:|---:|---|
| `infrastructure.db` | OpenStreetMap / Geofabrik (`southern-zone-261127.osm.pbf`) | 2026-11-27 | 91,264 facilities/lamps | 16.96 MiB | ODbL 1.0 |
| `route_context.db` | OpenStreetMap / Geofabrik (`southern-zone-261127.osm.pbf`) | 2026-11-27 | 455,087 context features | 35.16 MiB | ODbL 1.0 |
| `road_network.db` | OpenStreetMap / Geofabrik (`southern-zone-261127.osm.pbf`) | 2026-11-27 | 823,719 nodes · 177,140 ways · 910,322 segments · 277 restrictions | 129.93 MiB | ODbL 1.0 |
| `population.db` | WorldPop India Constrained 100 m (`ind_pop_2025_CN_100m_R2025A_v1.tif`) | 2025 | 823,382 grid cells | 17.16 MiB | CC BY 4.0 |
| `illumination.db` | NOAA/EOG VIIRS VNL V2 (`VNL_npp_2024_global_vcmslcfg_v2_c202502261200`) | 2024 | 33,350 grid cells | 0.78 MiB | CC BY 4.0 |

Because `road_network.db` (129.93 MiB) exceeds GitHub's 100 MiB per-file limit, processed `.db` binaries are excluded from Git commits and distributed separately in `SafeZone_Processed_Datasets.zip` via **GitHub Releases** (`v1.0.0-academic-preview`). See [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) for source URLs, SHA-256 checksums, and licence terms.

---

## Methodology & Algorithms

### 1. V2.2 MCDA Scoring (`context_scoring_v2.py` & `route_context.py`)
Locations and 100 m route midpoint samples are evaluated across **6 environmental dimensions** using linear distance decay $s(d, r) = 1 - 0.8 \cdot \frac{d}{r}$ for $0 \le d \le r$:

| Dimension | Mapped Indicators & Search Radii | Daytime Weight | Nighttime Weight |
|---|---|---:|---:|
| **Lighting** | `road_lit_yes` (25 m), `street_lamps` (50 m), or capped VIIRS 2024 radiance (night only) | 10% | 30% |
| **Public Activity** | `shops`, `food`, `bank`, `atm` (100 m), `marketplace`, `fuel` (150 m), `pharmacies` (250 m) with OSM `opening_hours` checks | 25% | 25% |
| **Settlement** | `residential_buildings`, `commercial_buildings` (100 m), or capped WorldPop 2025 proxy | 10% | 5% |
| **Emergency** | `police_stations`, `hospitals`, `clinics`, `fire_stations` (1,000 m) | 15% | 15% |
| **Transport** | `bus_stops`, `railway_stations` (250 m) | 15% | 10% |
| **Pedestrian** | `sidewalk_evidence`, `pedestrian_way`, `crossings` (25–50 m) | 25% | 15% |

- **Evidence Gates:** A numerical index (`100 - weighted mapped support`) is published **only** when `>= 60%` of route length has positive indicators and `>= 3` dimensions cover `>= 20%` of the route.
- **Negative Tag Protection:** Explicit OSM negative tags (`lit=no`, `sidewalk=no`) zero out that dimension locally and cannot be overridden by satellite radiance.

### 2. WorldPop 2025 & VIIRS 2024 Integration
- **WorldPop 2025 (`population_service.py`):** Evaluates a 5×5 pixel neighborhood (~500 m × 500 m). Requires `>= 20/25` valid pixels (`MIN_VALID=20`); scaled by `min(1.0, people / 1000)` and capped at **60% (`MAX_STRENGTH=0.6`)** of the settlement dimension. Takes `max(building_evidence, pop_proxy)` without double-counting.
- **VIIRS 2024 (`illumination_service.py`):** Applied at **night only**. Requires `>= 10` cloud-free observations (`MIN_OBSERVATIONS=10`); scaled by `min(1.0, radiance / 30.0)` and capped at **50% (`MAX_STRENGTH=0.5`)** of the lighting dimension. Never overrides `lit=no`.

### 3. A*, Dijkstra & Infrastructure-Weighted Routing (`offline_routing.py`, `weighted_routing.py`)
- **Exact Graph Search:** Supports both **A\*** (admissible Haversine heuristic divided by mode max speed) and **Dijkstra** over `(node_id, way_trail, prev_node)` turn-restriction states. Single-mode `run()` verifies `equal_cost` agreement between A* and Dijkstra before returning results.
- **Mode Rules & Turn Restrictions:** Enforces mode-specific road classes, speeds, barriers (e.g., bollards passable for walking/cycling, blocked for cars), `oneway` / `oneway:foot` / `oneway:bicycle`, ordinary via-node restrictions, and multi-way `via` `no_*` turn restrictions.
- **Infrastructure Weighting:** Computes a 200 m `SupportGrid` across the search window and minimizes edge cost:
  $$C(e) = T(e) \times \left(1 + \lambda \cdot \left(1 - \frac{S(e)}{100}\right)\right)$$
  over $\lambda \in \{1.0, 3.0, 6.0\}$, plus overlap-penalized diversity ($\text{penalty} \in \{0.5, 1.5, 3.0\}$). Alternatives are accepted only if detour $\le 25\%$ above fastest travel time and shared road length $\le 80\%$.
- **Route Comparison (`route_comparison_v2.py`):** Computes $\text{Infrastructure Utility} = 0.65 \cdot \text{mean} + 0.35 \cdot p_{10} - 10 \cdot \min(1, \text{gap}/L)$ and $\text{Balanced Utility} = \text{Infrastructure Utility} - 20 \cdot \text{extra\_time}$, assigning a preference only when utility difference $\ge 5.0$ points and coverages differ by $\le 15\%$.

### 4. Machine Learning Research Methodology & Historical Results (Archived / Disabled)
The `ml/` module contains a historical research benchmark (`ml/train.py`, `ml/feature_engineering.py`, `ml/preprocessing.py`) comparing **Logistic Regression**, **Decision Tree**, and **Random Forest** on `2,000` spatiotemporal feature vectors generated from `750` synthetic Delhi-area records (`data/incidents.csv`), using an 80/20 stratified split and a recall-prioritized composite score ($0.6 \times \text{Recall} + 0.4 \times \text{F1}$).

| Algorithm | Accuracy | Precision | Recall | F1-Score | Composite Score | Status |
|---|---:|---:|---:|---:|---:|---|
| Logistic Regression (scaled) | 0.9800 | 1.0000 | 0.9758 | 0.9877 | 0.9805 | Historical Synthetic |
| **Decision Tree** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | **1.0000** | Historical Synthetic (Archived) |
| Random Forest | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | Historical Synthetic |

> **Synthetic-Data Limitations:** The 100% metrics reflect **synthetic target derivation and feature-label leakage** in the historical 750-row Delhi demonstration dataset (`ml/saved_model/metrics.json`). They do **not** represent real-world crime prediction accuracy in Chennai or anywhere else. Live ML inference (`backend/services/ml_service.py`) is intentionally disabled and returns `risk_score: None` (`data_insufficient`).

---

## Installation & Quick Start

### Option A: Automated Windows Setup (`setup.bat` & `start.bat`)
1. Extract `SafeZone_AI_Portable.zip` (or clone this repository and place `SafeZone_Processed_Datasets.zip` in the project root).
2. Double-click or run `setup.bat` from the project directory:
   ```cmd
   setup.bat
   ```
   `setup.bat` checks Python 3.11+, creates `.venv`, installs `requirements.txt`, generates `.env` with a cryptographically random `SECRET_KEY`, initializes a fresh local `database/womens_safety.db`, and installs/verifies the 5 processed geographical databases.
3. Launch the web application:
   ```cmd
   start.bat
   ```
4. Open **http://127.0.0.1:5000** in your browser.

### Option B: Manual Setup (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# Generate and add SECRET_KEY to .env:
python -c "import secrets; print(secrets.token_hex(32))"
python -m database.init_db
python -m scripts.install_datasets --archive path\to\SafeZone_Processed_Datasets.zip
$env:SAFEZONE_OFFLINE_RESEARCH = "1"
python -m backend.app
```

Optional: Create a local administrator account interactively:
```powershell
python -m scripts.provision_admin
```

See [docs/INSTALLATION.md](docs/INSTALLATION.md) and [docs/USER_GUIDE.md](docs/USER_GUIDE.md) for full details.

---

## Testing

Run the release verification suites and pytest inside the virtual environment:
```powershell
.\.venv\Scripts\python.exe -m scripts.verify_release
.\.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_hardening_offline.py --ignore=tests/test_all.py
.\.venv\Scripts\python.exe -m scripts.install_datasets --verify-only
```
*(Note: `tests/test_hardening_offline.py` imports `pandas` for `ml/feature_engineering.py`; on Windows machines with Smart App Control / WDAC blocking newly downloaded `.pyd` files in `.venv`, run that suite in a pre-trusted research Python environment. See [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md) for exact observed outputs.)*

---

## API Overview

| Method | Endpoint | Auth / CSRF | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Server & database health (`mode: public_academic_demo` when `PUBLIC_DEMO=True`) |
| `GET` | `/api/csrf` | Public | Issues session-bound CSRF token for `X-CSRF-Token` |
| `POST` | `/api/check-safety` | Public + CSRF | Chennai V2.2 MCDA location assessment + WorldPop/VIIRS context |
| `GET` | `/api/public-analytics` | Public | Non-personal OSM counts + archived synthetic ML benchmark |
| `POST` | `/api/routes/safe-route` | Public + CSRF | Offline V3 (`driving`, `walking`, `cycling`) or HTTPS OSRM driving routes |
| `POST` | `/api/routes/facilities` | Public + CSRF | Nearest police, hospitals, clinics, fire stations (`infrastructure.db`) |
| `POST` | `/api/register`, `/api/login`, `/api/logout` | Public + CSRF | Account lifecycle with server-side session token revocation |
| `GET/POST/PUT/DELETE` | `/api/trusted-contacts` | Login + CSRF | Owner-scoped emergency contacts CRUD |
| `POST/GET` | `/api/incidents/report`, `/api/incidents/my-reports` | Login + CSRF | Citizen incident reporting |
| `POST/GET` | `/api/sos`, `/api/sos/history` | Login + CSRF | SOS alert logging & simulated notification summary |
| `GET/PUT/POST` | `/api/admin/*` | Admin + CSRF | System stats, report moderation, SOS history, historical ML metrics |

Full request/response contracts are documented in [docs/API_REFERENCE.md](docs/API_REFERENCE.md).

---

## Security Features

- Session-bound CSRF validation (`X-CSRF-Token` via `hmac.compare_digest`) on all mutating `/api/` routes.
- Server-side `auth_sessions` token-hash registry with 30-minute expiry and logout revocation.
- Werkzeug password hashing (`scrypt`/`pbkdf2`), 12–128 character registration password policy, and explicit role checks (`@admin_required`).
- Strict `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and `Cache-Control: no-store` on API responses.
- Route-level `Flask-Limiter` throttling, JSON object type/length validation (max 2,000 chars/field, 32 KB body), and boolean coordinate rejection.
- Production startup guard refusing weak/missing `SECRET_KEY` or unapproved SQLite fallback.

---

## Project Limitations & Future Enhancements

### Current Limitations
- **Geographic Scope:** Offline V2.2 assessment and V3 routing cover the **Chennai study-region rectangle** (`12.75–13.35° N, 79.95–80.40° E`) only.
- **No Validated Crime Model:** Real event-level Chennai incident datasets are not available in this repository; crime prediction remains disabled.
- **Routing Assumptions:** Offline V3 uses static road-class speed assumptions, has no live traffic or road-closure feeds, snaps to road nodes within 300 m (no door-to-door connectors), and cannot resolve conditional/time-dependent legal access tags.
- **Simulated SOS Dispatch:** Emergency SOS logs to the database and displays formatted map links, but real SMS/email delivery requires an externally verified provider and contact consent workflow.
- **OS Dependencies:** Regenerating `population.db` / `illumination.db` from multi-GB GeoTIFFs requires `rasterio` in a separate geospatial environment; Windows Application Control may block unsigned Cython `.pyd` extensions (`pandas`, `pyosmium`) inside newly created `.venv` folders.

### Future Enhancements
- Ingestion and spatial/temporal validation of official, consented Chennai incident & streetlight datasets.
- Live municipal streetlight telemetry and GTFS transit schedule integration.
- Persistent TLS-secured MySQL / PostgreSQL backend with Redis-backed distributed rate limiting.
- Verified multi-channel emergency dispatch (SMS/WhatsApp/email) with explicit trusted-contact opt-in consent.

---

## Academic & Dataset Attribution

- **Street Network & Infrastructure:** Data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), extracted from [Geofabrik Southern Zone](https://download.geofabrik.de/asia/india/southern-zone.html) (`southern-zone-261127.osm.pbf`), distributed under **ODbL 1.0**.
- **Residential Population Estimates:** [WorldPop](https://www.worldpop.org/) India 2025 Constrained 100 m (`ind_pop_2025_CN_100m_R2025A_v1.tif`), **CC BY 4.0**.
- **Nighttime Area Radiance:** NOAA / Earth Observation Group (EOG), Payne Institute for Public Policy, Colorado School of Mines — [VIIRS VNL V2](https://eogdata.mines.edu/products/vnl/) 2024 annual masked composite (`VNL_npp_2024_global_vcmslcfg_v2_c202502261200`), **CC BY 4.0**.
- **Source Code Licensing:** See [docs/LICENSING.md](docs/LICENSING.md) for recommended open-source licensing options (MIT / Apache 2.0, pending author and institution approval).
