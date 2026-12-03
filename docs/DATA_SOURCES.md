# SafeZone AI — Data Sources, Attribution & Checksums

## 1. Processed Geographical Databases

| Database | Path | Records | Size (Bytes) | SHA-256 Checksum |
|---|---|---:|---:|---|
| `infrastructure.db` | `datasets/infrastructure/processed/infrastructure.db` | 91,264 rows | 17,784,832 | `a318e302f740ac332603b5367c0b3f6bcdaa54818d5ddb4a50e15d571cba8154` |
| `route_context.db` | `datasets/infrastructure/processed/route_context.db` | 455,087 rows | 36,864,000 | `88e35534f3b44b190656cd540f24164111fbe75bad0efd52e73bdae959c62141` |
| `road_network.db` | `datasets/infrastructure/processed/road_network.db` | 823,719 nodes · 177,140 ways · 910,322 segments · 277 restrictions | 136,245,248 | `7c9feb6417f7d2027170b65085972e5da5e681e7e9841ea3c79cad4714625b2b` |
| `population.db` | `datasets/environment/processed/population.db` | 823,382 grid cells | 17,993,728 | `9dbb7847e21129542d6a101a222e14b35f55c7cd914511aebea4a17` |
| `illumination.db` | `datasets/environment/processed/illumination.db` | 33,350 grid cells | 819,200 | `3a0686c2e47f1f316a15b81599517e60d967abe5fa931c0262c3e02fe24156ff` |

---

## 2. Source Details, Reference Dates & Redistribution Verification

### 2.1 OpenStreetMap / Geofabrik Southern India Snapshot
- **Source File:** `southern-zone-261127.osm.pbf` (560,610,056 bytes; raw `.osm.pbf` excluded from repository and release archives).
- **Reference Date:** 2026-11-27 (`261127` Geofabrik extract; derived DBs built 2026-11-28 / 2026-11-29).
- **Source URLs:**
  - https://download.geofabrik.de/asia/india/southern-zone.html
  - https://www.openstreetmap.org/copyright
- **Coverage:** `infrastructure.db` spans Southern India; `route_context.db` and `road_network.db` cover extraction rectangles `[[12.75, 13.35, 79.95, 80.40], [16.75, 17.25, 81.50, 82.10]]`. Active web routing & assessment enforce the Chennai study region (`12.75–13.35° N, 79.95–80.40° E`).
- **Licence & Redistribution Permission:** **Open Database License (ODbL) 1.0** (https://opendatacommons.org/licenses/odbl/1-0/). Redistribution of derived SQLite databases is permitted with attribution (`© OpenStreetMap contributors`) and ODbL 1.0 licence notice.

### 2.2 WorldPop India 2025 Constrained Residential Population (100 m)
- **Source File:** `ind_pop_2025_CN_100m_R2025A_v1.tif` (742 MiB raw GeoTIFF excluded).
- **Reference Year:** 2025 (Release R2025A v1, EPSG:4326, `1/1200°` resolution).
- **Source URL:** https://data.worldpop.org/GIS/Population/Global_2015_2030/R2025A/2025/IND/v1/100m/constrained/ind_pop_2025_CN_100m_R2025A_v1.tif
- **Derived Processing:** Regional subsetting + 5×5 pixel neighborhood totals (`prepare_population.py`).
- **Licence & Redistribution Permission:** **Creative Commons Attribution 4.0 International (CC BY 4.0)** (https://creativecommons.org/licenses/by/4.0/). Redistribution is permitted with attribution to WorldPop (University of Southampton) and indication of changes; data must not be used for discrimination, exploitation, surveillance, or harm.

### 2.3 NOAA / EOG VIIRS Nighttime Lights V2 (2024 Annual Composite)
- **Source Files:** `VNL_npp_2024_global_vcmslcfg_v2_c202502261200.average_masked.dat.tif.gz` and `.cf_cvg.dat.tif.gz` (~2.2 GiB raw GeoTIFFs excluded).
- **Reference Year:** 2024 annual composite (composite date 2025-02-26, EPSG:4326, `1/240°` resolution).
- **Source URL:** https://eogdata.mines.edu/products/vnl/
- **Derived Processing:** Regional extraction of native cells (`nW/cm²/sr` radiance + cloud-free observation count, `prepare_illumination.py`), no interpolation.
- **Licence & Redistribution Permission:** **Creative Commons Attribution 4.0 International (CC BY 4.0)** (https://creativecommons.org/licenses/by/4.0/). Redistribution is permitted with EOG attribution: *"This product was made utilizing VIIRS Nighttime Lights (VNL) V2 data produced by the Earth Observation Group, Payne Institute for Public Policy, Colorado School of Mines."*

### 2.4 Synthetic Historical Incident Benchmark (`data/incidents.csv`)
- **Description:** 750 synthetic Delhi-area demonstration rows (`28.497–28.719° N, 77.089–77.336° E`) labelled `Synthetic Demonstration Dataset (Historical Pattern Simulation)`.
- **Status:** Retained strictly for archived offline ML benchmark reproducibility (`ml/train.py`, `ml/saved_model/metrics.json`). **Never** used for live predictions or Chennai assessments. See [CHENNAI_DATA_REGISTER.md](CHENNAI_DATA_REGISTER.md).
