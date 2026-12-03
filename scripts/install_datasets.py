"""Install and verify SafeZone AI processed geographical SQLite databases.

Extracts the five processed databases from SafeZone_Processed_Datasets.zip
(or an optional HTTPS GitHub Release asset URL) into their expected directories,
checks SHA-256 checksums, and verifies SQLite integrity and required tables.
"""
import argparse
from contextlib import closing
import hashlib
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_NAME = "SafeZone_Processed_Datasets.zip"

DATASETS = {
    "datasets/infrastructure/processed/infrastructure.db": {
        "sha256": "a318e302f740ac332603b5367c0b3f6bcdaa54818d5ddb4a50e15d571cba8154",
        "tables": {"infrastructure", "metadata"},
        "count_table": "infrastructure",
    },
    "datasets/infrastructure/processed/route_context.db": {
        "sha256": "88e35534f3b44b190656cd540f24164111fbe75bad0efd52e73bdae959c62141",
        "tables": {"context", "metadata"},
        "count_table": "context",
    },
    "datasets/infrastructure/processed/road_network.db": {
        "sha256": "7c9feb6417f7d2027170b65085972e5da5e681e7e9841ea3c79cad4714625b2b",
        "tables": {"metadata", "nodes", "ways", "segments", "restrictions"},
        "count_table": "segments",
    },
    "datasets/environment/processed/population.db": {
        "sha256": "9dbb7847e21129542d6a101a222e14b3684f517b35f55c7cd914511aebea4a17",
        "tables": {"metadata", "population"},
        "count_table": "population",
    },
    "datasets/environment/processed/illumination.db": {
        "sha256": "3a0686c2e47f1f316a15b81599517e60d967abe5fa931c0262c3e02fe24156ff",
        "tables": {"metadata", "illumination"},
        "count_table": "illumination",
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def verify_database(path: Path, spec: dict, check_hash: bool = True) -> tuple[bool, str]:
    if not path.is_file():
        return False, f"MISSING: {path}"
    if check_hash:
        actual = sha256_file(path)
        if actual != spec["sha256"]:
            return False, f"CHECKSUM MISMATCH: {path} (expected {spec['sha256']}, got {actual})"
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                return False, f"CORRUPT SQLite file: {path}"
            tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                )
            }
            if not spec["tables"].issubset(tables):
                return False, f"INVALID SCHEMA in {path}: expected {sorted(spec['tables'])}, found {sorted(tables)}"
            count = conn.execute(f'SELECT COUNT(*) FROM "{spec["count_table"]}"').fetchone()[0]
            if count <= 0:
                return False, f"EMPTY TABLE {spec['count_table']} in {path}"
            return True, f"OK ({count:,} rows in {spec['count_table']})"
    except (sqlite3.Error, OSError) as exc:
        return False, f"UNREADABLE SQLite file {path}: {exc}"


def verify_all(root: Path = ROOT, check_hash: bool = True) -> bool:
    all_ok = True
    for rel, spec in DATASETS.items():
        ok, msg = verify_database(root / rel, spec, check_hash=check_hash)
        prefix = "[OK]" if ok else "[FAIL]"
        print(f"{prefix} {rel}: {msg}")
        if not ok:
            all_ok = False
    if not all_ok:
        print(
            "\nMissing or invalid processed geographical databases.\n"
            f"Obtain {ARCHIVE_NAME} from GitHub Release v1.0.0-academic-preview and run:\n"
            f"  python -m scripts.install_datasets --archive path/to/{ARCHIVE_NAME}",
            file=sys.stderr,
        )
    return all_ok


def find_archive(explicit: Path | None) -> Path | None:
    if explicit is not None:
        return explicit if explicit.is_file() else None
    candidates = [
        ROOT / ARCHIVE_NAME,
        ROOT.parent / ARCHIVE_NAME,
        Path.home() / "Downloads" / ARCHIVE_NAME,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def download_archive(url: str, target_dir: Path) -> Path:
    if not url.startswith("https://"):
        raise ValueError("Dataset download URL must use HTTPS.")
    dest = target_dir / ARCHIVE_NAME
    print(f"[*] Downloading {url} ...")
    req = Request(url, headers={"User-Agent": "SafeZoneDatasetInstaller/1.0"})
    with urlopen(req, timeout=120) as resp, dest.open("wb") as out:
        shutil.copyfileobj(resp, out, 1024 * 1024)
    return dest


def install_from_archive(archive_path: Path, root: Path = ROOT) -> bool:
    if not archive_path.is_file():
        raise FileNotFoundError(f"Dataset archive not found: {archive_path}")
    print(f"[*] Extracting datasets from {archive_path} ...")
    with tempfile.TemporaryDirectory(prefix="safezone_ds_") as td:
        tmp_dir = Path(td)
        extracted = {}
        with zipfile.ZipFile(archive_path, "r") as zf:
            members = {Path(info.filename).as_posix(): info for info in zf.infolist() if not info.is_dir()}
            # Match either root-relative paths (datasets/...) or bare filenames
            by_name = {Path(name).name: name for name in members}
            for rel in DATASETS:
                member_key = rel if rel in members else by_name.get(Path(rel).name)
                if not member_key:
                    raise ValueError(f"Archive missing required database: {rel}")
                info = members[member_key]
                parts = Path(info.filename).parts
                if Path(info.filename).is_absolute() or ".." in parts:
                    raise ValueError(f"Unsafe archive entry path: {info.filename}")
                if info.file_size > 512 * 1024 * 1024:
                    raise ValueError(f"Archive entry exceeds safety limit: {info.filename}")
                tmp_db = tmp_dir / Path(rel).name
                with zf.open(info, "r") as src, tmp_db.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                ok, msg = verify_database(tmp_db, DATASETS[rel], check_hash=True)
                if not ok:
                    raise ValueError(msg)
                extracted[rel] = tmp_db

        for rel, tmp_db in extracted.items():
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(tmp_db), str(dest))
            print(f"[+] Installed {rel}")
    return verify_all(root=root, check_hash=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help=f"Path to {ARCHIVE_NAME}")
    parser.add_argument("--url", type=str, help=f"HTTPS URL to download {ARCHIVE_NAME}")
    parser.add_argument("--verify-only", action="store_true", help="Verify already-installed databases only")
    parser.add_argument("--skip-hash", action="store_true", help="Skip SHA-256 check during --verify-only")
    args = parser.parse_args()

    if args.verify_only:
        return 0 if verify_all(check_hash=not args.skip_hash) else 1

    if args.url:
        with tempfile.TemporaryDirectory(prefix="safezone_dl_") as td:
            archive = download_archive(args.url, Path(td))
            ok = install_from_archive(archive)
            return 0 if ok else 1

    archive = find_archive(args.archive)
    if archive is None:
        print(
            f"[ERROR] Could not locate {ARCHIVE_NAME}.\n"
            f"Pass --archive <path> or --url <https-release-url> to install processed datasets.",
            file=sys.stderr,
        )
        return 1
    try:
        ok = install_from_archive(archive)
        return 0 if ok else 1
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"[ERROR] Dataset installation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
