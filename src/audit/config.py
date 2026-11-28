"""Project-wide paths and constants (single source of truth)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
PROCESSED_DB = PROCESSED_DIR / "audit.duckdb"
SQL_DIR = ROOT / "sql"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

SEED = 2026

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
LABS = {  # feature name -> lab.labname, exactly as spelled in eICU
    "creatinine": "creatinine",
    "bun": "BUN",
    "sodium": "sodium",
    "potassium": "potassium",
    "chloride": "chloride",
    "bicarbonate": "bicarbonate",
    "glucose": "glucose",
    "calcium": "calcium",
    "wbc": "WBC x 1000",
    "hgb": "Hgb",
    "hct": "Hct",
    "platelets": "platelets x 1000",
    # Lactate: value plus a lactate_measured yes/no indicator (DECISIONS.md).
    "lactate": "lactate",
}
FEATURES = [*VITALS, *LABS]
STATS = ["min", "max", "mean"]

# Physiologically plausible ranges (deliberately wide: they catch recording errors such as
# 0 for "not measured", not genuine extremes). Units as stored in eICU.
PLAUSIBLE_RANGES = {
    "heart_rate": (20, 300),  # beats/min
    "resp_rate": (3, 80),  # breaths/min
    "spo2": (50, 100),  # %
    "map_noninvasive": (20, 250),  # mmHg
    "creatinine": (0.1, 30),  # mg/dL
    "bun": (1, 300),  # mg/dL
    "sodium": (100, 190),  # mmol/L
    "potassium": (1.5, 10),  # mmol/L
    "chloride": (60, 150),  # mmol/L
    "bicarbonate": (3, 60),  # mmol/L
    "glucose": (10, 2000),  # mg/dL
    "calcium": (2, 20),  # mg/dL
    "wbc": (0.1, 300),  # K/uL
    "hgb": (2, 25),  # g/dL
    "hct": (6, 75),  # %
    "platelets": (2, 2000),  # K/uL
    "lactate": (0.1, 40),  # mmol/L
}
AGE_RANGE = (18, 90)  # 90 = recoded '> 89'

# Label prevalence sanity bounds for the real cohort (ICU cohorts: roughly 5-20%).
PREVALENCE_BOUNDS = {"label_hosp_mort": (0.03, 0.30), "label_icu_mort": (0.01, 0.25)}

# Distinct hospital IDs remaining after cohort filters (real data, verified by test).
EXPECTED_COHORT_HOSPITALS = 186

# eICU table name -> file in RAW_DIR
TABLES = {
    "patient": "patient.csv.gz",
    "hospital": "hospital.csv.gz",
    "vitalperiodic": "vitalPeriodic.csv.gz",
    "vitalaperiodic": "vitalAperiodic.csv.gz",
    "lab": "lab.csv.gz",
    "apachepatientresult": "apachePatientResult.csv.gz",
}
