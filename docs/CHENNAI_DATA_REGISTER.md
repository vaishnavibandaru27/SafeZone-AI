# Data provenance register — 2026-11-27

Discovery date is not a data collection date. No external raw data was successfully downloaded into the runtime. Source catalog and search evidence only. No external data has been imported into the database or used for training.

| Candidate | Publisher / source | Catalog / download | Geographic scope | Status and limitation |
|---|---|---|---|---|
| Tamil Nadu Crime Data 2023 | State Police via OpenCity | https://data.opencity.in/dataset/tamil-nadu-crime-data-2023 ; https://data.opencity.in/dataset/178dac25-3381-4fd3-8793-66b77ffd549a/resource/af64a5fb-296c-4729-b591-846757d2be8a/download/tn_cr_statistics_2023.pdf | Tamil Nadu, city-level including Chennai | Aggregates, not precise incident locations. Licence and complete columns not verified. |
| Chennai police stations | Greater Chennai Police / OpenCity | https://data.opencity.in/dataset/?organization=greater-chennai-police | Chennai | Catalog discovery; raw URL, coordinate fields, licence and quality not verified. |
| Chennai health centres | Greater Chennai Corporation / OpenCity | https://data.opencity.in/dataset/chennai-healthcare-uphcs-and-uchcs | Chennai | CSV/KML advertised. Raw data, location accuracy, current hours and licence not verified. |
| Road crashes | Greater Chennai Police / OpenCity | https://data.opencity.in/dataset/?organization=greater-chennai-police&res_format=CSV&res_format=PDF | Chennai | Catalog discovery, not equivalent to harassment risk. |
| Street and ward data | GCC / OpenCity | https://data.opencity.in/dataset/?groups=chennai&organization=greater-chennai-corporation&res_format=CSV | Chennai | Infrastructure context only. No verified working streetlight data. |
| Government open data | Government of India | https://www.data.gov.in/ | India / Tamil Nadu | Search lead; no imported dataset. |

For each candidate before ingestion: save original bytes and SHA-256; identify release date, actual collection date, original URL, licence, geographic bounds, row/field counts, missingness, duplicates, coordinates and geocoding accuracy. Do not geocode city-level totals to centroids and treat them as incidents. Audit possible victim identifiers; do not expose exact sensitive incident locations. Facility points are not safety guarantees. No population or activity density data has been validated.

## Original supplied synthetic dataset
750 rows; columns: incident_id, incident_type, latitude, longitude, severity, date, time, description, source. All 750 source values label the data Synthetic Demonstration Dataset (Historical Pattern Simulation). Bounds: latitude 28.497422–28.719155, longitude 77.088642–77.335557 (Delhi area). Exact duplicate rows: 0. The supplied database also has 750 synthetic incidents. Retained for research only. No claim of Chennai coverage.

## Future model gate
Require a reviewed event-level dataset and independent target outcomes, known reporting coverage, appropriate denominators or exposure measures, time-safe historical features, spatial or temporal holdout, validation-only model selection and a final untouched test set. Document class imbalance, calibration, uncertainty, model and scaler pairing and artifact hashes. Never assume absence of reported incidents means safety. Original model files retained, live prediction intentionally disabled. Existing 11 feature names preserved; feature semantics have been modified for recent-event calculation, requiring a fresh model if ever enabled. No valid retraining has been performed.
