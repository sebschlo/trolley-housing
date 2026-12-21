"""Bundle the exact raw downloads the model used, or restore them from a bundle.

Public sources change and sometimes disappear. This keeps a copy of the bytes the
model and its calibrations were built from, so someone else can rebuild every
number even after a publisher updates a file.

    uv run --locked --project model python model/scripts/archive_raw.py archive
    uv run --locked --project model python model/scripts/archive_raw.py restore <bundle.tar.gz>

`archive` writes dist/missing-units-raw-<date>.tar.gz (dist/ is git-ignored) with
every file listed in data/raw/fetch_log.json whose source is in model/sources.toml
or model/sources.d/, after checking each file against its recorded SHA-256, plus a
MANIFEST.json of URL, size, checksum, access time, publisher and license.
`restore` unpacks a bundle into data/raw/, refuses any file whose checksum does not
match the manifest, and adds the entries to fetch_log.json.

Publishing a bundle (a GitHub release asset or a Zenodo record) is left to the
team; check each source's license first (MANIFEST.json lists them).
"""

import argparse
import datetime as dt
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
RAW = REPO / "data" / "raw"
LOG = RAW / "fetch_log.json"
DIST = REPO / "dist"
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_data import load_manifest  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def manifest_entries() -> list[dict]:
    """fetch_log entries for every source the model's manifests list, with terms."""
    sources = load_manifest()
    log = json.loads(LOG.read_text(encoding="utf-8"))
    entries = []
    for name, meta in sorted(log.items()):
        key = name.split("/")[0]
        if key not in sources:
            continue
        spec = sources[key]
        entries.append({"path": name, "source": key, "url": meta["url"], "bytes": meta["bytes"],
                        "sha256": meta["sha256"], "accessed": meta["accessed"],
                        "publisher": spec.get("publisher", ""), "license": spec.get("license", "")})
    return entries


def archive(out: Path | None = None) -> Path:
    entries = manifest_entries()
    missing = [e["path"] for e in entries if not (RAW / e["path"]).exists()]
    if missing:
        sys.exit(f"missing raw files (run fetch_data.py first): {missing[:5]}")
    changed = [e["path"] for e in entries if sha256(RAW / e["path"]) != e["sha256"]]
    if changed:
        sys.exit(f"files differ from fetch_log.json checksums: {changed[:5]}")
    DIST.mkdir(exist_ok=True)
    out = out or DIST / f"missing-units-raw-{dt.date.today().isoformat()}.tar.gz"
    manifest = json.dumps({"created": dt.date.today().isoformat(), "files": entries},
                          indent=2).encode("utf-8")
    with tarfile.open(out, "w:gz") as tar:
        info = tarfile.TarInfo("MANIFEST.json")
        info.size = len(manifest)
        tar.addfile(info, io.BytesIO(manifest))
        for e in entries:
            tar.add(RAW / e["path"], arcname=f"raw/{e['path']}")
    return out


def restore(bundle: Path) -> int:
    with tarfile.open(bundle, "r:gz") as tar:
        manifest = json.loads(tar.extractfile("MANIFEST.json").read())
        expected = {f"raw/{e['path']}": e for e in manifest["files"]}
        for member in tar.getmembers():
            if member.name == "MANIFEST.json":
                continue
            entry = expected.get(member.name)
            if entry is None or not member.isfile():
                sys.exit(f"unexpected member in bundle: {member.name}")
            data = tar.extractfile(member).read()
            if hashlib.sha256(data).hexdigest() != entry["sha256"]:
                sys.exit(f"checksum mismatch for {entry['path']}; nothing further restored")
            dest = RAW / entry["path"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
    log = json.loads(LOG.read_text(encoding="utf-8")) if LOG.exists() else {}
    for e in manifest["files"]:
        log[e["path"]] = {k: e[k] for k in ("url", "bytes", "sha256", "accessed")}
    LOG.write_text(json.dumps(dict(sorted(log.items())), indent=2) + "\n", encoding="utf-8")
    return len(manifest["files"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("archive")
    r = sub.add_parser("restore")
    r.add_argument("bundle", type=Path)
    args = parser.parse_args()
    if args.command == "archive":
        path = archive()
        print(f"Wrote {path.relative_to(REPO)} ({path.stat().st_size / 1e6:.0f} MB)")
    else:
        print(f"Restored {restore(args.bundle)} files into {RAW.relative_to(REPO)}")
