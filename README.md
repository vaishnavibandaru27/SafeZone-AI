# SafeZone AI

**Chennai Safety Awareness & Infrastructure-Weighted Route Assessment**

An academic full-stack geospatial prototype built with **Python/Flask**, **SQLite / MySQL**, **Leaflet.js**, and **Bootstrap 5**. Covers the **Chennai study region** (`12.75–13.35° N, 79.95–80.40° E`), evaluating mapped OpenStreetMap infrastructure, WorldPop 2025 residential population, and VIIRS 2024 nighttime radiance.

> **Important Notice:** Infrastructure indices (`100 - weighted mapped support`) and route comparisons reflect **mapped environmental context only**. They are **not** crime predictions, live street-lighting status, pedestrian footfall counts, or safety guarantees. **In an emergency, call 112 directly.**

---

## Highlights & Feature Status

| Capability | Status | Summary |
|---|---|---|
| **Chennai V2.2 MCDA Assessment** | Implemented | 6-dimension environmental index with day/night weights and strict coverage gates (`>= 3` dimensions, `>= 60%` coverage). |
| **WorldPop 2025 & VIIRS 2024 Lookup** | Implemented | Offline SQLite spatial grids; capped settlement (60%) and night-only radiance (50%) proxies. |
| **Offline V3 Graph Routing** | Experimental | Local (`127.0.0.1`) A* / Dijkstra routing for **driving**, **walking**, and **cycling** with turn restrictions and bounded-detour alternatives. |
| **OSRM External Routing & Facilities** | Implemented | Optional HTTPS OSRM driving provider plus offline nearest emergency facilities (`infrastructure.db`). |
| **Auth, Contacts, Reports & Admin** | Implemented (Local) | Session-bound CSRF, token-hash revocation, rate limiting, CSP headers, and role-based admin access. |
| **SOS Dispatch** | Simulated | Logs alerts and formats map links; `SIMULATE_NOTIFICATIONS=True` by default (no live SMS/SMTP gateway). |
| **ML Crime Risk Model (`ml/`)** | Archived / Disabled | Synthetic Delhi benchmark (`data/incidents.csv`) retained for academic reference only; live inference disabled. |

---

## Screenshots

| Chennai V2.2 Assessment & Live Map | Offline V3 Route Polylines |
| :---: | :---: |
| ![Chennai V2.2 Assessment](docs/screenshots/01_chennai_assessment.png) | ![Offline V3 Route Polylines](docs/screenshots/02_route_map_polylines.png) |
| **Side-by-Side Route Comparison** | **Hardened Sign-In** |
| ![Route Comparison Cards](docs/screenshots/03_route_comparison.png) | ![Login Page](docs/screenshots/04_login_page.png) |

---

## Architecture Overview

```mermaid
flowchart LR
    Browser["Leaflet.js + Bootstrap 5 + security.js (CSRF)"]
    Flask["Flask App (backend/app.py)<br/>Session Store · Limiter · CSP"]
    Services["MCDA Scoring (V2.2) · Offline V3 A*/Dijkstra · WorldPop & VIIRS"]
    GeoDB[("Processed Geo SQLite (5 DBs)")]
    AppDB[("SQLite / MySQL App DB")]

    Browser <-->|JSON + X-CSRF-Token| Flask --> Services
    Services --> GeoDB
    Flask --> AppDB
```

**Stack:** Python 3.11+ · Flask 3 · Flask-Limiter · Gunicorn · SQLite / PyMySQL · Leaflet.js · Bootstrap 5 · Chart.js · Scikit-learn (offline research only)

---

## Quick Start (Windows)

### 1. Clone & Install Datasets
Because `road_network.db` (`129.93 MiB`) exceeds GitHub's 100 MiB file limit, the five processed databases are distributed in **`SafeZone_Processed_Datasets.zip`** under [Releases](https://github.com/vaishnavibandaru27/SafeZone-AI/releases/tag/v1.0.0-academic-preview) (or use the all-in-one **`SafeZone_AI_Portable.zip`**).

```powershell
git clone https://github.com/vaishnavibandaru27/SafeZone-AI.git
cd SafeZone-AI
setup.bat
.\.venv\Scripts\python.exe -m scripts.install_datasets --url https://github.com/vaishnavibandaru27/SafeZone-AI/releases/download/v1.0.0-academic-preview/SafeZone_Processed_Datasets.zip
start.bat
```

Open **http://127.0.0.1:5000** in your browser. Optional local admin setup:
```powershell
.\.venv\Scripts\python.exe -m scripts.provision_admin
```

### 2. Run Tests
```powershell
.\.venv\Scripts\python.exe -m scripts.verify_release
.\.venv\Scripts\python.exe -m pytest -v --ignore=tests/test_hardening_offline.py --ignore=tests/test_all.py
```

---

## Documentation

| Guide | Contents |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | System diagrams, request lifecycle, and database schema |
| [Algorithms & Methodology](docs/ALGORITHMS.md) | V2.2 MCDA weights, WorldPop/VIIRS rules, A* / Dijkstra, weighted routing, archived ML pipeline |
| [Data Sources & Checksums](docs/DATA_SOURCES.md) | OSM/Geofabrik, WorldPop 2025, VIIRS 2024 URLs, SHA-256 hashes, and licences |
| [Installation Guide](docs/INSTALLATION.md) | Automated `setup.bat`, manual venv setup, dataset installer, Windows Application Control notes |
| [User Demonstration Guide](docs/USER_GUIDE.md) | Step-by-step walkthrough for location checks, routing, accounts, and admin tools |
| [API Reference](docs/API_REFERENCE.md) | REST endpoints, CSRF rules, rate limits, and payload schemas |
| [Test Results](docs/TEST_RESULTS.md) | Fresh-environment verification outputs and live server checks |
| [Licensing & Attribution](docs/LICENSING.md) | Source-code licence recommendation and third-party dataset/package licences |

---

## Limitations & Attribution

- **Limitations:** Restricted to the Chennai extraction rectangle (`12.75–13.35° N, 79.95–80.40° E`); no live traffic or validated crime model; assumed road-class speeds and 300 m node snapping; SOS delivery simulated locally.
- **Data Attribution:** Street & infrastructure © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) / Geofabrik (ODbL 1.0) · Population: [WorldPop](https://www.worldpop.org/) India 2025 100 m (CC BY 4.0) · Nighttime radiance: NOAA / [EOG Colorado School of Mines](https://eogdata.mines.edu/products/vnl/) VIIRS VNL 2024 (CC BY 4.0).
