# SafeZone AI — User Demonstration Guide

## 1. Launch & Homepage Overview
1. Run `start.bat` and open **http://127.0.0.1:5000**.
2. Review the academic notice: indices represent mapped OSM/satellite context (`100 - weighted mapped support`), not crime predictions or safety guarantees.

## 2. Chennai V2.2 Location Assessment
1. Click any quick **Chennai Reference Area** chip (e.g., **Nungambakkam / Valluvar Kottam** or **Chennai Central / Park Town**), click **Check My Location** (if browser geolocation is within Chennai), enter `lat, lon` in the coordinate box and click **Assess**, or click any point inside Chennai on the **Live Safety Map**.
2. Observe:
   - The circular **Risk Index / 100** gauge (`V2.2 · MAPPED EVIDENCE` when `>= 3` dimensions and `>= 60%` coverage are met, or `Insufficient Evidence` otherwise).
   - **6-Dimension Evidence Breakdown:** Lighting, Emergency, Public Activity, Settlement, Transport, Pedestrian.
   - **WorldPop 2025** neighborhood resident count (5×5 pixel window) and **VIIRS 2024** nighttime radiance (`nW/cm²/sr`) + cloud-free observation count.
3. Click **Find nearby facilities** in the Route/Facilities area to inspect nearest mapped police stations, hospitals, clinics, and fire stations from `infrastructure.db`.

## 3. Offline V3 Multi-Modal Route Planner
1. Scroll to the **Route Planner** (`#route-planner`).
2. Select **Offline V3 — Chennai experimental** as the routing engine.
3. Choose travel mode: **Driving**, **Walking**, or **Cycling**.
4. Choose assessment scenario (**Current India time**, **Day**, or **Night**).
5. Click **Fill test coordinates** (or enter any two Chennai coordinates within 15 km for driving/cycling, or 6 km for walking) and click **Find Routes**.
6. Inspect:
   - Color-coded route polylines on the map (fastest baseline + weighted + diverse alternatives).
   - Side-by-side comparison cards showing distance, assumed duration, road-node snap distances, mapped facilities/lamps along the corridor, V2.2 deficit breakdown, WorldPop/VIIRS context, and `comparison_v2` preference note.

## 4. Account, Contacts, Reporting & Admin Portal (Local Mode)
*(Enabled when `PUBLIC_DEMO=False` in `.env`.)*
1. Click **Sign Up** (`/register`) and create a user with a 12–128 character password.
2. Open **Contacts** (`/contacts`) to add/edit/delete trusted emergency contacts.
3. Open **Report** (`/report`) to log a citizen hazard report on the map.
4. Click **SOS Alert** to test database logging and simulated notification formatting (`SIMULATE_NOTIFICATIONS=True`).
5. Run `python -m scripts.provision_admin` locally to create an administrator account, then sign in at `/login` and visit `/admin` for moderation and archived ML metrics.
