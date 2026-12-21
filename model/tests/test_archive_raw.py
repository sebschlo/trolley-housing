"""Raw-data bundle round trip on a tiny fake data/raw directory."""

import hashlib
import json
import sys
import tarfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import archive_raw


@pytest.fixture
def fake_raw(tmp_path, monkeypatch):
    raw = tmp_path / "data" / "raw"
    (raw / "bps_county").mkdir(parents=True)
    content = b"year,fips,units\n2025,42101,1000\n"
    (raw / "bps_county" / "co2025a.txt").write_bytes(content)
    (raw / "other").mkdir()
    (raw / "other" / "x.txt").write_bytes(b"not in the manifests")
    log = {
        "bps_county/co2025a.txt": {"url": "https://example.gov/co2025a.txt", "bytes": len(content),
                                   "sha256": hashlib.sha256(content).hexdigest(),
                                   "accessed": "2026-10-28T00:00:00+00:00"},
        "other/x.txt": {"url": "https://example.gov/x.txt", "bytes": 20, "sha256": "0" * 64,
                        "accessed": "2026-10-28T00:00:00+00:00"},
    }
    (raw / "fetch_log.json").write_text(json.dumps(log))
    monkeypatch.setattr(archive_raw, "RAW", raw)
    monkeypatch.setattr(archive_raw, "LOG", raw / "fetch_log.json")
    monkeypatch.setattr(archive_raw, "DIST", tmp_path / "dist")
    monkeypatch.setattr(archive_raw, "load_manifest", lambda: {
        "bps_county": {"publisher": "U.S. Census Bureau", "license": "Public domain"}})
    return raw, content


def test_archive_keeps_only_manifest_sources_with_terms(fake_raw, tmp_path):
    bundle = archive_raw.archive(tmp_path / "b.tar.gz")
    with tarfile.open(bundle) as tar:
        names = tar.getnames()
        manifest = json.loads(tar.extractfile("MANIFEST.json").read())
    assert names == ["MANIFEST.json", "raw/bps_county/co2025a.txt"]
    assert manifest["files"][0]["license"] == "Public domain"


def test_restore_round_trip_verifies_checksums(fake_raw, tmp_path):
    raw, content = fake_raw
    bundle = archive_raw.archive(tmp_path / "b.tar.gz")
    (raw / "bps_county" / "co2025a.txt").unlink()
    assert archive_raw.restore(bundle) == 1
    assert (raw / "bps_county" / "co2025a.txt").read_bytes() == content


def test_archive_refuses_changed_files(fake_raw, tmp_path):
    raw, _ = fake_raw
    (raw / "bps_county" / "co2025a.txt").write_bytes(b"changed")
    with pytest.raises(SystemExit):
        archive_raw.archive(tmp_path / "b.tar.gz")
