"""Project-wide paths and constants (single source of truth)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
SQL_DIR = ROOT / "sql"
REPORTS_DIR = ROOT / "reports"

# Feature window: [0, WINDOW_MINUTES) minutes after ICU (unit) admission.
WINDOW_MINUTES = 1440

# Distinct hospitalid values in the raw demo patient table (verified 2026-11-27, see
# DECISIONS.md). PhysioNet's description says "20 of the larger hospitals";
# the data has 186 distinct hospital IDs.
EXPECTED_RAW_HOSPITALS = 186

# Chosen features (from reports/candidate_missingness.md; reasons in DECISIONS.md).
# Each gets min / max / mean over the window.
VITALS = {  # feature name -> source column
    "heart_rate": "vitalperiodic.heartrate",
    "resp_rate": "vitalperiodic.respiration",
    "spo2": "vitalperiodic.sao2",
    "map_noninvasive": "vitalaperiodic.noninvasivemean",
}
LABS = [  # lab.labname values, exactly as spelled in eICU
    "creatinine",
    "BUN",
    "sodium",
    "potassium",
    "chloride",
    "bicarbonate",
    "glucose",
    "calcium",
    "WBC x 1000",
    "Hgb",
    "Hct",
    "platelets x 1000",
]
# Lactate is kept separately: its value plus a measured yes/no indicator.
LACTATE = "lactate"

# eICU table name -> file in RAW_DIR
TABLES = {
    "patient": "patient.csv.gz",
    "hospital": "hospital.csv.gz",
    "vitalperiodic": "vitalPeriodic.csv.gz",
    "vitalaperiodic": "vitalAperiodic.csv.gz",
    "lab": "lab.csv.gz",
    "apachepatientresult": "apachePatientResult.csv.gz",
}
