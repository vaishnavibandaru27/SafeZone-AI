# SafeZone AI — Processed Geographical Datasets Directory

Large processed SQLite databases are excluded from regular Git commits because `road_network.db` (129.93 MiB) exceeds GitHub's 100 MiB file-size limit.

## Automated Installation
1. Download `SafeZone_Processed_Datasets.zip` from GitHub Release `v1.0.0-academic-preview`.
2. Run from the repository root:
   ```powershell
   python -m scripts.install_datasets --archive path\to\SafeZone_Processed_Datasets.zip
   ```
3. Verify installed databases:
   ```powershell
   python -m scripts.install_datasets --verify-only
   ```

Expected target files after installation:
- `datasets/infrastructure/processed/infrastructure.db`
- `datasets/infrastructure/processed/route_context.db`
- `datasets/infrastructure/processed/road_network.db`
- `datasets/environment/processed/population.db`
- `datasets/environment/processed/illumination.db`

See [docs/DATA_SOURCES.md](../docs/DATA_SOURCES.md) for source URLs, SHA-256 checksums, reference dates, and redistribution licences (ODbL 1.0 and CC BY 4.0).
