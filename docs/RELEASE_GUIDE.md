# SafeZone release candidate — installation and academic deployment

## Read this first
This is a reconstructed release candidate, assembled from the hardening archive and ten successive patches, including the reported local Windows import fixes. It is not a copy of your live Windows directory. No original user records were changed. The two public SQLite snapshots generated on your computer are required; they are not included here. The route-context database should contain 455,087 rows and the base infrastructure database 91,264 rows if you use the same snapshots. Raw PBF and raw crime records are unnecessary at runtime. If you have other local edits, preserve and compare them before merging.

## A. Create a separate local release directory
Stop the old server. Extract `safezone_release_candidate.zip` into a NEW directory. Open its `women_safety` folder in VS Code. Run the following from the new folder, using PowerShell. Do not overwrite the old directory.

```powershell
$old = "$HOME\Downloads\women_safety_hardening_candidate (1)\women_safety"
New-Item -ItemType Directory -Force datasets\infrastructure\processed
Copy-Item "$old\datasets\infrastructure\processed\infrastructure.db" datasets\infrastructure\processed\
Copy-Item "$old\datasets\infrastructure\processed\route_context.db" datasets\infrastructure\processed\
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-runtime.txt
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
notepad .env
```
Use the generated value as `SECRET_KEY`. For the local account demonstration set `APP_ENV=development`, `PUBLIC_DEMO=False`, `DB_ENGINE=sqlite`, `SIMULATE_NOTIFICATIONS=True`, `DB_FALLBACK_SQLITE=False`, and the approved `ROUTING_URL` (same driving provider as your working app). Do not paste credentials into chat or commit .env. `GEOCODING_URL` is optional. If Python 3.11 is not installed, install an approved current compatible Python from python.org; do not disable Windows Application Control. The runtime no longer imports ML dependencies during Flask startup. Research dependencies remain separate in requirements.txt; install them only in a research environment.

```powershell
python -m database.init_db
python -m scripts.provision_admin
python -m scripts.verify_release
python -m backend.app
```
All verification suites must pass before hosting. Use new test users in this release, not the historical private DB. Open http://127.0.0.1:5000 and test the homepage, GPS/map selection, facilities, route, gauge, analytics, login/logout, contact/report ownership and admin access. Simulated SOS is not delivery. Verify old accounts separately if you choose to migrate them; do not copy a private database to a public repo. If a command fails, stop and inspect its exact output.

## B. Package public OSM data
Stop Flask before packaging. Run:

```powershell
python -m scripts.public_data pack
Get-Item datasets\public\osm-demo.zip
```
This reads ONLY the two public OSM snapshots and checks table names, column sets, matching snapshot names, integrity and nonempty tables. It rejects archives at or above 95 MiB. It cannot guarantee that the records were not manually modified: review names, metadata and licence before committing. The source archive is under ODbL; redistribution of the derived databases must retain attribution and ODbL access. The public ZIP provides the reusable SQLite databases; include the attribution README. Never add the 560 MB PBF, private database, raw Karnataka FIR file, private incident reports, credentials, local backups or original Git history.

## C. Verify release security and dependencies

```powershell
python -m pip check
python -m pip install pip-audit bandit
python -m pip_audit -r requirements-runtime.txt
python -m bandit -r backend scripts
```
Review every finding; fix or document it rather than suppressing it. Use Gitleaks on the clean repository and original history if applicable. Rotate old secret and default account passwords even if not uploading old history. Do not rewrite history or force-push without approval. Run the full browser tests again after any dependency changes. To lock compatible audited runtime versions, use a fresh environment with only runtime packages installed, run `python -m pip freeze > requirements-runtime.lock.txt`, audit that file and change the Render build command to use it. The supplied bounded requirements are not a verified security lock.

## D. GitHub
Start with an empty private GitHub repository (do not initialize it with README if using these commands). Use GitHub Desktop or Git installed on Windows. The release ZIP intentionally has no .git history. Do not push the original repository. Run the following in the NEW folder. Review the staged file list BEFORE committing:

```powershell
git init -b main
git add .
git status --short
git diff --cached --stat
git ls-files
```
Ensure `datasets/public/osm-demo.zip`, `datasets/public/README.md`, `render.yaml`, `.python-version`, source files and archived synthetic `metrics.json` are included. Ensure `.env`, user database, raw PBF/FIR, local .venv, model pickles, backups and any credentials are excluded. Only then:

```powershell
git commit -m "SafeZone academic prototype release"
git remote add origin https://github.com/YOUR_USERNAME/YOUR_REPOSITORY.git
git push -u origin main
```
Replace the example URL with your own repository URL. Authenticate using GitHub's approved sign-in flow. If a remote already exists, inspect it first rather than force pushing. Keep the repository private until you review licensing and secrets. The GitHub direct file size limit is 100 MiB; the packing script uses a lower limit.

## E. Public academic demo on Render (free)
Connect the repository using Render Dashboard > New > Blueprint, or create a Python Web Service using the same settings as render.yaml. Use repository root, Python from .python-version, build `pip install -r requirements-runtime.txt && python -m scripts.public_data unpack`, start `gunicorn --workers 1 --threads 2 --timeout 90 --bind 0.0.0.0:$PORT 'backend.app:create_app()'`, health check `/api/health`. Set `APP_ENV=production`, `PUBLIC_DEMO=True`, `DB_ENGINE=sqlite`, `DB_FALLBACK_SQLITE=False`, `SIMULATE_NOTIFICATIONS=True`, `ROUTING_MODE=driving`, strong generated `SECRET_KEY`, and `ROUTING_URL` pointing to a permitted HTTPS OSRM driving endpoint. The Blueprint prompts for the URL. Public demonstration providers may throttle or be unavailable; use them only in accordance with their usage policy. Geocoder disabled unless an approved endpoint is configured. No frontend secrets. No external DB required for this demo because it uses only read-only public geographical data. The allowlist disables account creation/login, admin, private contacts, report creation and SOS delivery. Do not turn off PUBLIC_DEMO on a free service using SQLite. The homepage displays a demo notice.

After deployment, open `/api/health` and confirm HTTP 200 and `mode: public_academic_demo`. Check HTTPS geolocation, Chennai route, day/night gauge, infrastructure metrics, analytics, and that /api/admin/statistics and /api/register are blocked. Repeat after a restart. Check logs without exposing coordinates or credentials. Do not advertise this as a live emergency service. Render free services can sleep, have ephemeral disks, and block common SMTP ports; the build restores the public data on each deploy. Runtime is not a delivery guarantee.

## F. Full hosted system — separate release gate
The original account/report/contact modules remain available locally. A full multi-user deployment is NOT approved. It requires a persistent external MySQL database with verified TLS and least-privilege credentials, migrations/backups/restore tests, durable shared rate limiting, contact consent and tested HTTPS notification delivery, privacy/retention policy, browser/security tests, dependency audit, monitoring, and independent model validation. PostgreSQL/Supabase is not implemented in this code. Render free PostgreSQL expires; no persistent SQLite storage on a free web service. Keep emergency delivery disabled until the real provider is independently verified. This release does not bypass these requirements to make a demo appear complete.

## References
- Render Flask: https://render.com/docs/deploy-flask
- Render free tier: https://render.com/docs/free
- Render Python versions: https://render.com/docs/python-version
- GitHub large files: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github
- OSM copyright: https://www.openstreetmap.org/copyright
- Geofabrik Southern Zone: https://download.geofabrik.de/asia/india/southern-zone.html
- ODbL: https://opendatacommons.org/licenses/odbl/1-0/
- OSRM API: https://project-osrm.org/docs/v5.15.2/api/
