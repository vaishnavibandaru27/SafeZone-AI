# SafeZone AI — System Architecture

## 1. High-Level Architecture Diagram

```mermaid
flowchart LR
    subgraph Client["Frontend (Vanilla JS + Bootstrap 5 + Leaflet)"]
        UI["index.html / unified_app.js<br/>dashboard.html · map.html · report.html · contacts.html · admin.html"]
        SecJS["security.js<br/>Auto X-CSRF-Token & escapeHTML()"]
    end

    subgraph WebApp["Flask Application (backend/app.py)"]
        Middleware["before_request / after_request<br/>PUBLIC_DEMO gate · Session validation · CSRF & JSON caps · CSP headers · Limiter"]
        Blueprints["Blueprints<br/>auth · safety · route · incident · contact · sos · admin"]
    end

    subgraph Engines["Domain & Geospatial Services"]
        Context["route_context.py + context_scoring_v2.py<br/>V2.2 6-Dim MCDA + Opening Hours"]
        EnvLookup["population_service.py + illumination_service.py<br/>WorldPop 2025 + VIIRS 2024"]
        OfflineV3["offline_routing.py + weighted_routing.py + offline_web.py<br/>A* / Dijkstra + Turn Restrictions + 200m SupportGrid"]
        Compare["route_comparison_v2.py<br/>Utility Ranking (Detour <= 25%)"]
        Fac["infrastructure_service.py + route_infrastructure.py"]
        MLStub["ml_service.py (Live inference disabled)"]
    end

    subgraph Storage["Databases"]
        Geo[("Read-Only Geo SQLite<br/>infrastructure.db · route_context.db · road_network.db<br/>population.db · illumination.db")]
        AppDB[("Transactional App DB<br/>SQLite (womens_safety.db) or MySQL (schema.sql)")]
    end

    UI --> SecJS --> Middleware --> Blueprints
    Blueprints --> Context & OfflineV3 & Fac & MLStub
    Context --> EnvLookup
    OfflineV3 --> Context & Compare
    Context & OfflineV3 & EnvLookup & Fac --> Geo
    Blueprints --> AppDB
```

## 2. Routing & Assessment Data Flow

```mermaid
sequenceDiagram
    participant U as Browser UI
    participant F as Flask (/api/routes/safe-route)
    participant R as offline_web.py / weighted_routing.py
    participant G as road_network.db
    participant C as route_context.db + infrastructure.db
    participant E as population.db + illumination.db

    U->>F: GET /api/csrf -> csrf_token
    U->>F: POST /api/routes/safe-route (origin, dest, mode, period, X-CSRF-Token)
    F->>F: Validate CSRF, bounds (Chennai rectangle), local 127.0.0.1 check
    F->>R: research_routes(start, end, period, travel_mode)
    R->>G: Load regional nodes, ways, directed segments, turn restrictions
    R->>R: Snap endpoints (<= 300 m) & run baseline A* fastest path
    R->>C: Build 200 m SupportGrid over search window
    R->>E: Batch lookup WorldPop 2025 & VIIRS 2024 cells
    R->>R: Run weighted A* (lambda=1,3,6) + overlap-penalized diversity
    R->>C: Re-evaluate final route geometries at 100 m midpoint samples (V2.2)
    R->>R: Compare candidate utilities (route_comparison_v2.py)
    R-->>U: GeoJSON waypoints + V2.2 breakdown + comparison_v2
```

## 3. Application Database Schema (`database/schema.sql` / `database/init_db.py`)

| Table | Purpose | Key Constraints |
|---|---|---|
| `users` | Registered user and administrator accounts | `email UNIQUE`, `password_hash`, `role` (`user`/`admin`) |
| `auth_sessions` | Server-side session revocation registry | `token_hash PRIMARY KEY`, `FOREIGN KEY (user_id) ON DELETE CASCADE` |
| `trusted_contacts` | User-owned emergency contacts | `FOREIGN KEY (user_id) ON DELETE CASCADE` |
| `sos_alerts` | Logged SOS triggers with coordinates & status | `FOREIGN KEY (user_id) ON DELETE CASCADE` |
| `incident_reports` | Citizen hazard submissions with moderation status | `FOREIGN KEY (user_id) ON DELETE SET NULL` |
| `incidents` | Historical/benchmark records table (unused in live V2.2) | Indexed on `(latitude, longitude)` |
| `risk_zones` | Legacy risk zones table (returns `[]` in live service) | `zone_id`, `risk_score` |
| `model_evaluations` | Archived ML benchmark run logs | `algorithm`, `accuracy`, `precision_score`, `recall_score`, `f1_score` |
