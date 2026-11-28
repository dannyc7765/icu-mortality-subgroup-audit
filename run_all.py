"""Single entry point: raw data -> extraction -> validation -> models -> evaluation -> report."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from audit import evaluate, extract, models, plots, report  # noqa: E402
from audit.explore import write_missingness_report  # noqa: E402


def step(name: str) -> None:
    """Print a visible step header."""
    print(f"\n=== {name} ===", flush=True)


def main() -> int:
    """Run every pipeline step in order; stop at the first failure."""
    step("1. Download eICU-CRD Demo (checksum-verified)")
    if subprocess.run([sys.executable, str(ROOT / "scripts" / "download_data.py")]).returncode:
        return 1

    step("2. Candidate feature missingness (pre-cohort)")
    write_missingness_report()

    step("3. Extract cohort, features, labels, APACHE (sql/01-03)")
    print(extract.run().to_string(index=False))

    step("4. Validate (pytest on fixture and real data)")
    if subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT).returncode:
        print("Validation failed: stopping before modelling.")
        return 1

    step("5. Models: hospital-grouped 5-fold out-of-fold predictions")
    models.run()

    step("6. Evaluate: metrics, bootstrap CIs, subgroups, calibration")
    evaluate.run()
    plots.run(evaluate.load_evaluation_frame())

    step("7. Report: reports/REPORT.md, reports/per_hospital.md, README results")
    report.run()
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
