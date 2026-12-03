# SafeZone AI — Algorithms & Methodology

## 1. V2.2 Multi-Criteria Decision Analysis (MCDA) (`context_scoring_v2.py`, `route_context.py`)

SafeZone AI evaluates mapped environmental support—not crime probability—across **6 orthogonal dimensions**.

### 1.1 Distance Decay Function
For a mapped feature at straight-line planar distance $d$ (meters) and search radius $r$ (meters):
$$s(d, r) = \begin{cases} 1 - 0.8 \cdot \frac{d}{r} & \text{if } 0 \le d \le r \\ 0 & \text{otherwise} \end{cases}$$
At $d = 0$, support strength is $1.0$; at the search boundary $d = r$, support strength decays to $0.2$.

### 1.2 Dimension Radii & Day/Night Weights
| Dimension | Indicators (Radii) | Day Weight | Night Weight |
|---|---|---:|---:|
| `lighting` | `road_lit_yes` (25 m), `street_lamps` (50 m), VIIRS night proxy | 10 | 30 |
| `activity` | `shops`, `food`, `bank`, `atm` (100 m), `marketplace`, `fuel` (150 m), `pharmacies` (250 m) | 25 | 25 |
| `settlement` | `residential_buildings`, `commercial_buildings` (100 m), WorldPop proxy | 10 | 5 |
| `emergency` | `police_stations`, `hospitals`, `clinics`, `fire_stations` (1,000 m) | 15 | 15 |
| `transport` | `bus_stops`, `railway_stations` (250 m) | 15 | 10 |
| `pedestrian` | `sidewalk_evidence` (25 m), `crossings` (50 m), `pedestrian_way` (25 m) | 25 | 15 |

*(Note: `route_context.py` retains legacy V1 presence weights `DAY=(10,25,10,25,15,15)` and `NIGHT=(30,25,5,25,10,5)` alongside the primary `V2.2-experimental` `context_v2` block above.)*

### 1.3 Opening Hours & Negative Tag Rules
- **Scheduled Activity (`scheduled_open`):** Parses OSM `opening_hours` (`24/7`, `Mo-Fr 09:00-18:00`, semicolon-separated spans) against IST time (`Asia/Kolkata`). During daytime, unknown-hours establishments contribute a reduced `0.4 * strength` proxy; at night, unscheduled establishments receive `0.0`.
- **Negative Tags:** Nearby `road_lit_no` (`lit=no`) zeroes `lighting` (`mixed_nearby_tags` or `negative_tag_nearby`); `sidewalk_no` zeroes `pedestrian`.
- **Summary Index & Evidence Gate:** Routes are sampled at uniform ~100 m intervals. Let $\bar{S}$ be the length-weighted mean support index (`0–100`). Then:
  $$\text{Infrastructure Deficit} = 100 - \bar{S}$$
  A numeric index is returned **only** if `positive_indicator_coverage_pct >= 60%` and at least `3` dimensions have `>= 20%` route presence.

---

## 2. WorldPop 2025 & VIIRS 2024 Integration

- **WorldPop 2025 (`population_service.py`):**
  - Pre-aggregated 5×5 pixel neighborhood sums (`1/1200°` resolution, ~100 m pixels in EPSG:4326).
  - Eligibility gate: `valid_pixels >= 20` out of `25`.
  - Proxy strength: $\min(0.6, \; 0.6 \times \frac{\text{estimated\_people}}{1000})$.
  - Combined via $\max(\text{mapped\_building\_strength}, \text{population\_proxy})$—never summed.
- **VIIRS 2024 (`illumination_service.py`):**
  - Native `1/240°` (~500 m) EPSG:4326 annual masked radiance (`nW/cm²/sr`) and cloud-free observation count.
  - Applied **at night only**, and blocked whenever `road_lit_no` is present within 25 m.
  - Eligibility gate: `cloud_free_count >= 10`.
  - Proxy strength: $\min(0.5, \; 0.5 \times \frac{\max(0, \text{radiance})}{30.0})$.

---

## 3. Offline V3 Graph Routing (`offline_routing.py`)

### 3.1 Graph Extraction & Mode Filters
- Extracted from Geofabrik `southern-zone-261127.osm.pbf` using a pure-Python protobuf parser (`prepare_road_network.py`).
- **Endpoint Snapping:** Origin snaps to the nearest eligible outgoing node and destination to the nearest incoming node within `300 m` (no synthetic door-to-door connectors).
- **Mode Rules:**
  - `driving`: Motor-vehicle classes (`motorway` 80 km/h down to `road`/`service` 15 km/h), excludes barriers/conditional restrictions, honors `oneway` & roundabouts.
  - `walking`: Excludes `motorway*`, `trunk*` without sidewalks, `ford`; allows `steps` (2.5 km/h), `footway`/`pedestrian` (4.8 km/h), passable pedestrian barriers (`bollard`, `gate`, `stile`, etc.), ignores car `oneway` while honoring `oneway:foot`.
  - `cycling`: Excludes `motorway*`, `steps`, unpermitted `footway`/`pedestrian`; honors `oneway:bicycle=no` contraflow and `except=bicycle` turn exemptions.

### 3.2 A* & Dijkstra with Turn-Restriction State Space
Search operates over states $(\text{node}, \text{trail}, \text{prev\_node})$ where `trail` tracks the incoming way sequence:
- Enforces ordinary 3-member via-node restrictions (`no_left_turn`, `no_right_turn`, `no_straight_on`, `no_u_turn`, `only_*`).
- Enforces multi-way `via` `no_*` sequence restrictions (`__seq_no__`).
- **A\* Heuristic:** Admissible straight-line lower bound $h(n) = \frac{\text{Haversine}(n, \text{goal})}{v_{\max,\text{mode}}}$, capped at `1,000,000` expanded states.
- **Cross-Verification:** Standalone `offline_routing.run()` executes both A* and Dijkstra and asserts `math.isclose(astar, dijkstra)` before returning.

---

## 4. Infrastructure-Weighted Routing & Diversity (`weighted_routing.py`, `route_comparison_v2.py`)

1. Builds a 200 m planar `SupportGrid` covering the loaded subgraph bounding box, evaluating V2.2 `assess_sample` once per cell.
2. Searches weighted edge costs for $\lambda \in \{1.0, 3.0, 6.0\}$:
   $$C(u, v) = T(u, v) \cdot \left(1 + \lambda \cdot \left(1 - \frac{S(u, v)}{100}\right)\right)$$
3. Generates up to 2 overlap-penalized diverse alternatives using penalties $\{0.5, 1.5, 3.0\}$ on physical edges already used by accepted paths.
4. Rejects duplicates, detours $> 25\%$ above fastest assumed duration, or routes sharing $> 80\%$ of undirected edge length (`shared_fraction`).
5. Re-evaluates accepted paths with full 100 m V2.2 sampling and compares utilities in `route_comparison_v2.py`:
   - $\text{Infrastructure Utility} = 0.65 \cdot \text{mean\_index} + 0.35 \cdot p_{10} - 10 \cdot \min\left(1, \frac{\text{longest\_gap\_m}}{\text{length\_m}}\right)$
   - $\text{Balanced Utility} = \text{Infrastructure Utility} - 20 \cdot \text{extra\_time\_fraction}$
   - A preferred route is named only when utility lead $\ge 5.0$ points and coverage differences are $\le 15\%$.

---

## 5. Archived ML Research Benchmark (`ml/`)

- `ml/feature_engineering.py`: Extracts 11 spatiotemporal features (`nearby_incident_count`, `incident_density`, `avg_severity`, `high_severity_count`, `immediate_proximity_1km_count`, `min_distance_km`, `recent_incident_count`, `hour_of_day`, `day_of_week`, `is_night`, `is_weekend`).
- `ml/train.py`: Benchmarks Logistic Regression (scaled), Decision Tree (`max_depth=7`), and Random Forest (`n_estimators=120`, `max_depth=8`) on an 80/20 stratified split (`ALLOW_SYNTHETIC_RESEARCH=1` required).
- Disabled in live serving (`backend/services/ml_service.py`) because `data/incidents.csv` contains 750 synthetic Delhi-area records with feature-derived target labels.
