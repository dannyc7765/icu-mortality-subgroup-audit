"""Download the eICU-CRD Demo v2.0.1 tables this project uses into data/raw/."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import requests

BASE_URL = "https://physionet.org/files/eicu-crd-demo/2.0.1/"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
CHECKSUM_FILE = "SHA256SUMS.txt"

# Only the tables the pipeline reads; the full demo has 31.
TABLES = [
    "patient.csv.gz",  # one row per ICU stay: demographics, offsets, discharge status
    "hospital.csv.gz",  # hospital id, region, bed size
    "vitalPeriodic.csv.gz",  # 5-minute vitals (HR, RR, SpO2, temperature, invasive BP)
    "vitalAperiodic.csv.gz",  # intermittent vitals (non-invasive BP)
    "lab.csv.gz",  # lab results with offsets
    "apachePatientResult.csv.gz",  # APACHE IV predicted mortality (baseline)
]


def sha256(path: Path) -> str:
    """Return the hex SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(name: str, dest: Path) -> None:
    """Stream one file from PhysioNet to dest."""
    with requests.get(BASE_URL + name, stream=True, timeout=60) as resp:
        resp.raise_for_status()
        tmp = dest.with_suffix(dest.suffix + ".part")
        with tmp.open("wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                f.write(chunk)
        tmp.replace(dest)


def parse_checksums(path: Path) -> dict[str, str]:
    """Parse a 'digest  filename' checksum file into {filename: digest}."""
    sums: dict[str, str] = {}
    for line in path.read_text().splitlines():
        if line.strip():
            digest, name = line.split(maxsplit=1)
            sums[name.strip().lstrip("*")] = digest.lower()
    return sums


def main() -> int:
    """Download any missing tables and verify every file's checksum."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    checksum_path = RAW_DIR / CHECKSUM_FILE
    download(CHECKSUM_FILE, checksum_path)
    expected = parse_checksums(checksum_path)

    failures = 0
    for name in TABLES:
        dest = RAW_DIR / name
        if name not in expected:
            print(f"ERROR  {name}: not listed in {CHECKSUM_FILE}")
            failures += 1
            continue
        if dest.exists() and sha256(dest) == expected[name]:
            print(f"ok     {name} (already present)")
            continue
        print(f"fetch  {name}")
        download(name, dest)
        if sha256(dest) != expected[name]:
            print(f"ERROR  {name}: checksum mismatch")
            failures += 1
        else:
            print(f"ok     {name}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
