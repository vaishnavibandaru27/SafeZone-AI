# SafeZone AI — Licensing & Third-Party Attribution

## 1. Recommended Source-Code Licence (Pending Author & Institution Approval)

SafeZone AI is an academic prototype. Prior to making the GitHub repository public, the authors and supervising institution should formally approve and add a root `LICENSE` file. Two standard options are recommended:

1. **MIT License (Recommended for academic portfolios & broad reuse):**
   - Permissive, short, and compatible with Flask, Bootstrap, Leaflet, and Scikit-learn.
   - Allows reuse with copyright and disclaimer retention ("AS IS", without warranty—important for an academic non-certified safety prototype).
2. **Apache License 2.0 (Alternative if explicit patent-grant & notice clauses are preferred by the institution):**
   - Provides explicit patent protection and formal attribution (`NOTICE`) requirements alongside standard warranty disclaimers.

> **Important:** Any source-code licence chosen applies **only to original SafeZone AI source code** (`backend/`, `frontend/`, `ml/`, `scripts/`, `tests/`, `database/`). The processed geospatial databases remain governed by their respective upstream open-data licences (**ODbL 1.0** and **CC BY 4.0**).

---

## 2. Third-Party Dataset Licences

| Dataset | Upstream Licensor | Licence | Key Obligation |
|---|---|---|---|
| OpenStreetMap / Geofabrik Southern Zone | OpenStreetMap contributors / Geofabrik | **ODbL 1.0** | Retain copyright attribution (`© OpenStreetMap contributors`), distribute derived databases with ODbL 1.0 notice and Share-Alike. |
| WorldPop India 2025 Constrained 100 m | WorldPop, University of Southampton | **CC BY 4.0** | Credit WorldPop, link to CC BY 4.0, note regional subsetting/window aggregation; no discriminatory/surveillance misuse. |
| VIIRS Nighttime Lights V2 (2024) | Earth Observation Group (EOG), Colorado School of Mines | **CC BY 4.0** | Credit EOG (`Source: EOG, Colorado School of Mines` / product notice), link to CC BY 4.0, note subsetting. |

---

## 3. Core Python & Frontend Dependency Licences

- **Python Packages (`requirements.txt`):** Flask, Werkzeug, Jinja2, Click, ItsDangerous, MarkupSafe, Blinker (BSD-3-Clause); Flask-CORS, Flask-Limiter, Gunicorn, PyMySQL, pytest, joblib, python-dotenv (MIT); NumPy, Pandas, SciPy, Scikit-learn (BSD-3-Clause); Cryptography (Apache-2.0 / BSD-3-Clause); tzdata (Apache-2.0).
- **Frontend CDN Libraries:** Bootstrap 5.3 & Bootstrap Icons (MIT), Leaflet.js 1.9.4 (BSD-2-Clause), Chart.js (MIT), Inter & JetBrains Mono fonts (SIL Open Font License 1.1).
