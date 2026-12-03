# SafeZone AI — REST API Reference

All mutating endpoints (`POST`, `PUT`, `PATCH`, `DELETE`) under `/api/` require a session-bound `X-CSRF-Token` header obtained from `GET /api/csrf` and a valid JSON object payload (max 32 KB body, max 2,000 characters per string value).

---

## 1. System, Health & CSRF

| Endpoint | Method | Auth | Rate Limit | Description |
|---|---|---|---|---|
| `/api/health` | `GET` | Public | 120/min | Returns `{"status": "healthy", "database_engine": "SQLITE", "model_loaded": false, "risk_status": "data_insufficient"}` (or `mode: "public_academic_demo"`). Returns `503` if DB unavailable. |
| `/api/csrf` | `GET` | Public | 120/min | Issues/returns `{"csrf_token": "..."}` bound to the Flask session cookie. |

---

## 2. Geospatial Safety Assessment & Analytics (`safety_routes.py`)

### `POST /api/check-safety` (20/min)
Evaluates mapped environmental infrastructure, WorldPop 2025 population, and VIIRS 2024 illumination around a point.
- **Request JSON:**
  ```json
  {
    "latitude": 13.06184,
    "longitude": 80.25449,
    "radius_km": 5.0,
    "assessment_period": "auto",
    "datetime": "2026-12-04T21:30:00+05:30"
  }
  ```
- **Response (`200`):** Returns `query_context`, `risk_assessment` (`risk_score: null`, `data_status: "insufficient"`), `location_context` (with `context_v2` index, 6 dimensions, `population_context`, `illumination_context`), and empty `nearby_incidents` / `geospatial_summary`.

### Other Safety Endpoints
- `GET /api/sample-locations`: Returns Chennai-filtered study-area reference locations (`Chennai Central`, `Nungambakkam`, `T. Nagar`, `Guindy`, `Adyar`, `Velachery`).
- `GET /api/app-config`: Returns configured search radii (`0.5–25.0 km`) and risk display thresholds (`LOW < 40`, `MEDIUM 40–69`, `HIGH >= 70`).
- `GET /api/public-analytics` (10/min): Returns real aggregate row counts from `infrastructure.db` and `route_context.db`, plus archived synthetic ML benchmark metrics (`active_for_prediction: false`).
- `GET /api/risk-zones`: Returns `risk_zones: []` (synthetic zones disabled).

---

## 3. Routing & Facilities (`route_routes.py`)

### `POST /api/routes/safe-route` (10/min)
- **Request JSON:**
  ```json
  {
    "origin": [13.0827, 80.2707],
    "destination": [13.0600, 80.2500],
    "routing_engine": "offline_research",
    "travel_mode": "walking",
    "assessment_period": "night"
  }
  ```
- **Validation:**
  - `origin` and `destination` must both lie inside `CHENNAI_BOUNDS` (`12.75–13.35° N, 79.95–80.40° E`).
  - `routing_engine`: `"offline_research"` (requires `SAFEZONE_OFFLINE_RESEARCH=1`, `PUBLIC_DEMO=False`, and loopback client `127.0.0.1` / `::1`) or `"provider"` (requires `ROUTING_URL` and `travel_mode="driving"`).
  - `travel_mode`: `"driving"`, `"walking"`, or `"cycling"`.
- **Response (`200`):** Returns `routes` (each with `waypoints`, `distance_km`, `duration_minutes`, `infrastructure`, `context_assessment`, `mode_breakdown` for walking/cycling), `comparison_v2`, and `research_context` (`origin_snap_m`, `destination_snap_m`). Returns `503` with guidance if `road_network.db` is missing.

### `GET /api/routes/routing-status`
Returns `coverage`, `offline_enabled`, `road_database_present`, and `supported_modes`.

### `POST /api/routes/facilities` (4/min)
- **Request JSON:** `{"latitude": 13.06184, "longitude": 80.25449, "radius_km": 5}` (`radius_km` must be `3`, `5`, `10`, or `20`).
- **Response (`200`):** Nearest up to 5 facilities per category (`Police station`, `Hospital`, `Clinic`, `Fire station`) from `infrastructure.db`. Returns `503` if `infrastructure.db` is missing.

### `POST /api/routes/geocode` (10/min)
Proxies optional configured `GEOCODING_URL` (Nominatim-compatible, bounded to Chennai); returns `503` when unconfigured.

---

## 4. Authentication, Contacts, Incidents, SOS & Admin

| Blueprint | Endpoints | Access | Notes |
|---|---|---|---|
| **Auth** (`auth_routes.py`) | `POST /api/register` (3/min), `POST /api/login` (5/min), `POST /api/logout`, `GET /api/user` | Public | 12–128 char password; stores SHA-256 session token hash in `auth_sessions`. |
| **Contacts** (`contact_routes.py`) | `GET/POST /api/trusted-contacts`, `PUT/DELETE /api/trusted-contacts/<id>` | `@login_required` | Strictly owner-scoped (`WHERE user_id = %s`). |
| **Incidents** (`incident_routes.py`) | `GET /api/incidents/nearby`, `POST /api/incidents/report` (5/min), `GET /api/incidents/my-reports` | Public (`nearby`), `@login_required` (`report`, `my-reports`) | `nearby` returns empty list (no synthetic/private leaks). |
| **SOS** (`sos_routes.py`) | `POST /api/sos` (1/30s), `GET /api/sos/history` | `@login_required` | Rejects invalid coordinates; simulates notifications when `SIMULATE_NOTIFICATIONS=True`. |
| **Admin** (`admin_routes.py`) | `GET /api/admin/statistics`, `/charts-data`, `/reports`, `/sos-alerts`, `/ml-metrics`, `PUT /api/admin/reports/<id>`, `POST /api/admin/train-model` | `@admin_required` | Enforced via server-side DB role check; blocked in `PUBLIC_DEMO=True`. |
