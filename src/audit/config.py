"""Project-wide paths and constants (single source of truth)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
SQL_DIR = ROOT / "sql"
REPORTS_DIR = ROOT / "reports"

# Feature window: [0, WINDOW_MINUTES) minutes after ICU (unit) admission.
WINDOW_MINUTES = 1440

# eICU table name -> file in RAW_DIR
TABLES = {
    "patient": "patient.csv.gz",
    "hospital": "hospital.csv.gz",
    "vitalperiodic": "vitalPeriodic.csv.gz",
    "vitalaperiodic": "vitalAperiodic.csv.gz",
    "lab": "lab.csv.gz",
    "apachepatientresult": "apachePatientResult.csv.gz",
}
