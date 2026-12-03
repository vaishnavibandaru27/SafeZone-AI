# SafeZone AI — Installation Guide

## 1. Prerequisites
- **Operating System:** Windows 10/11 (batch scripts provided) or macOS/Linux (manual commands).
- **Python:** Python 3.11 or newer (verified on Python 3.15.0). Ensure `Add Python to PATH` is checked during installation.
- **Disk Space:** ~350 MB free (including `.venv` dependencies and ~182 MiB uncompressed processed SQLite databases).
- **Optional External Services:** MySQL 8+ (if switching from SQLite), HTTPS OSRM server (`ROUTING_URL`), HTTPS Nominatim server (`GEOCODING_URL`).

---

## 2. Automated Windows Setup (`setup.bat`)

If you downloaded `SafeZone_AI_Portable.zip`, all five processed geographical databases are already included. If you cloned the `SafeZone-AI` Git repository, download `SafeZone_Processed_Datasets.zip` from GitHub Release `v1.0.0-academic-preview` and place it in the project root (or parent directory) before running `setup.bat`.

Run:
```cmd
setup.bat
```

`setup.bat` automatically performs the following steps without modifying any source code:
1. Verifies Python 3.11+ is available.
2. Creates a local virtual environment at `.venv\`.
3. Installs dependencies from `requirements.txt`.
4. Copies `.env.example` to `.env` (if `.env` does not exist) and writes a fresh 64-hex random `SECRET_KEY`.
5. Initializes a clean private local SQLite database at `database/womens_safety.db`.
6. Verifies all five processed geographical databases (and extracts `SafeZone_Processed_Datasets.zip` automatically if found).

---

## 3. Dataset Installation Script (`scripts/install_datasets.py`)

To install or verify the five processed geographical databases independently:

```powershell
# Install from a local SafeZone_Processed_Datasets.zip archive:
.\.venv\Scripts\python.exe -m scripts.install_datasets --archive path\to\SafeZone_Processed_Datasets.zip

# Or install directly from an HTTPS GitHub Release asset URL:
.\.venv\Scripts\python.exe -m scripts.install_datasets --url https://github.com/<OWNER>/SafeZone-AI/releases/download/v1.0.0-academic-preview/SafeZone_Processed_Datasets.zip

# Verify integrity, schema, row counts, and SHA-256 checksums of installed databases:
.\.venv\Scripts\python.exe -m scripts.install_datasets --verify-only
```

Target paths created:
- `datasets/infrastructure/processed/infrastructure.db`
- `datasets/infrastructure/processed/route_context.db`
- `datasets/infrastructure/processed/road_network.db`
- `datasets/environment/processed/population.db`
- `datasets/environment/processed/illumination.db`

---

## 4. Starting the Application (`start.bat`)

Run:
```cmd
start.bat
```
This activates `.venv`, sets `SAFEZONE_OFFLINE_RESEARCH=1`, checks dataset availability, and starts Flask on **http://127.0.0.1:5000**.

To provision a local administrator account (optional, interactive):
```powershell
.\.venv\Scripts\python.exe -m scripts.provision_admin
```

---

## 5. Windows Application Control / Smart App Control Note

- `prepare_road_network.py` uses a **pure-Python OSM PBF parser** because compiled `pyosmium` binaries are blocked on hosts enforcing Windows Application Control.
- Flask runtime and Offline V3 routing (`requirements-runtime.txt`) require **no** Cython data-science wheels (`pandas`/`scikit-learn`). If Windows Application Control blocks newly downloaded `.pyd` extensions inside `.venv` (e.g., `pandas` when running `tests/test_hardening_offline.py` or `ml/train.py`), run offline ML scripts in a pre-trusted Python environment while keeping `.venv` for the web application and runtime tests.
