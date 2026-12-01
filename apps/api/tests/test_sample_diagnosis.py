from pathlib import Path
import subprocess
import sys


def test_recorded_diagnosis_matches_the_ranker_and_fixture():
    root = Path(__file__).resolve().parents[3]
    subprocess.run(
        [sys.executable, str(root / "scripts/export_sample_diagnosis.py"), "--check"],
        cwd=root,
        check=True,
    )
