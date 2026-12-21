"""Download every source in sources.toml and sources.d/*.toml into <repo>/data/raw/.

Usage:
    uv run python scripts/fetch_data.py            # fetch what is missing
    uv run python scripts/fetch_data.py --force    # re-download everything
    uv run python scripts/fetch_data.py bps_county # only some sources

Files already on disk are skipped. Each download is written to a temporary
name and renamed on success, so an interrupted run never leaves a truncated
file that later runs would mistake for complete.
"""

import argparse
import hashlib
import json
import os
import sys
import time
import tomllib
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT.parent / "data" / "raw"  # repo-root data/, gitignored
LOG = RAW / "fetch_log.json"
USER_AGENT = "trolley-housing-research (info@technicalassemblage.com)"


def expand(key: str, spec: dict) -> list[tuple[str, Path]]:
    """Turn one manifest entry into (url, destination) pairs."""
    out_dir = RAW / key
    if "tables" in spec:
        base = spec["base"]
        vintage = key.removeprefix("acs5_")
        urls = [f"{base}/data/5YRData/acsdt5y{vintage}-{t}.dat" for t in spec["tables"]]
        urls += [f"{base}/{p}" for p in spec.get("extra", [])]
    elif "years" in spec:
        first, last = spec["years"]
        pairs = []
        for y in range(first, last + 1):
            url = spec["url"].format(year=y)
            name = url.rsplit("/", 1)[-1]
            # Some APIs reuse one filename across years (QCEW: .../2024/.../23.csv).
            if str(y) not in name:
                name = f"{y}_{name}"
            pairs.append((url, out_dir / name))
        return pairs
    elif "arcgis" in spec:
        # An ArcGIS layer, paged as GeoJSON in WGS84; the page count comes from the layer.
        layer = spec["arcgis"]
        query = urllib.parse.urlencode({
            "where": "1=1", "outFields": spec["out_fields"], "outSR": 4326,
            "orderByFields": "OBJECTID", "f": "geojson", "resultRecordCount": ARCGIS_PAGE})
        return [(f"{layer}/query?{query}&resultOffset={offset}",
                 out_dir / f"page_{offset // ARCGIS_PAGE:04d}.geojson")
                for offset in range(0, _arcgis_count(layer), ARCGIS_PAGE)]
    elif "files" in spec:
        # Explicit {local_name = url}: for API URLs whose last path part is not a filename.
        return [(u, out_dir / name) for name, u in spec["files"].items()]
    else:
        urls = [spec["url"]]
    return [(u, out_dir / u.rsplit("/", 1)[-1]) for u in urls]


ARCGIS_PAGE = 2000


def _arcgis_count(layer: str) -> int:
    """Number of features in an ArcGIS layer, to plan its pages."""
    url = f"{layer}/query?where=1%3D1&returnCountOnly=true&f=json"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.load(resp)["count"]


def load_manifest() -> dict:
    """sources.toml plus additional source groups in sources.d/."""
    manifest = {}
    for path in [ROOT / "sources.toml", *sorted((ROOT / "sources.d").glob("*.toml"))]:
        for key, spec in tomllib.loads(path.read_text()).items():
            if key in manifest:
                sys.exit(f"duplicate source key {key!r} in {path.name}")
            manifest[key] = spec
    return manifest


def download(url: str, dest: Path, attempts: int = 4) -> dict:
    """Download with retries; census.gov drops connections under load."""
    for i in range(attempts):
        try:
            return _download_once(url, dest)
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(2 ** (i + 1))


def _download_once(url: str, dest: Path) -> dict:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    sha = hashlib.sha256()
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as f:
        while chunk := resp.read(1 << 20):
            sha.update(chunk)
            f.write(chunk)
    tmp.rename(dest)
    return {
        "url": url,
        "bytes": dest.stat().st_size,
        "sha256": sha.hexdigest(),
        "accessed": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("sources", nargs="*", help="manifest keys (default: all)")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    manifest = load_manifest()
    keys = args.sources or list(manifest)
    unknown = set(keys) - set(manifest)
    if unknown:
        sys.exit(f"unknown sources: {', '.join(sorted(unknown))}")

    planned = [pair for key in keys for pair in expand(key, manifest[key])]
    jobs = [(url, dest) for url, dest in planned if args.force or not dest.exists()]
    records = {}
    failures = []

    def run(job):
        url, dest = job
        try:
            return dest, download(url, dest), None
        except Exception as e:  # report every failure, keep going
            return dest, None, e

    with ThreadPoolExecutor(max_workers=3) as pool:
        for dest, record, err in pool.map(run, jobs):
            rel = str(dest.relative_to(RAW))
            if err:
                failures.append(rel)
                print(f"FAIL {rel}: {err}", file=sys.stderr)
            else:
                records[rel] = record
                print(f"ok   {rel} ({record['bytes'] / 1e6:.1f} MB)")

    RAW.mkdir(parents=True, exist_ok=True)
    # Merge under a lock: several fetches may run at once for different sources.
    with open(RAW / ".fetch_log.lock", "a+b") as lock:
        if fcntl is not None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        else:
            lock.seek(0, os.SEEK_END)
            if lock.tell() == 0:
                lock.write(b"\0")
                lock.flush()
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        try:
            log = json.loads(LOG.read_text()) if LOG.exists() else {}
            log = {rel: rec for rel, rec in log.items() if (RAW / rel).exists()} | records
            LOG.write_text(json.dumps(dict(sorted(log.items())), indent=2) + "\n")
        finally:
            if fcntl is not None:
                fcntl.flock(lock, fcntl.LOCK_UN)
            else:
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
    print(f"{len(jobs) - len(failures)} downloaded, {len(failures)} failed, "
          f"{len(planned) - len(jobs)} already present")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
