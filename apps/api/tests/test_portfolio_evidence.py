"""Guard group isolation, SQL reconciliation, and checked-in public evidence."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from evaluate_portfolio import evaluate  # noqa: E402
from publish_portfolio import publish, write_exports  # noqa: E402


def test_sql_batch_is_idempotent_and_matches_predictions(tmp_path):
    url = f"sqlite:///{tmp_path / 'portfolio.db'}"
    dashboard, first = publish(url)
    repeated, second = publish(url)
    assert first and not second
    assert dashboard == repeated
    evaluation = evaluate("all")
    for ranker, run in evaluation["runs"].items():
        cells = [cell for cell in dashboard["cells"] if cell["ranker"] == ranker]
        for key in ("cases", "top1_hits", "answerable", "answered", "healthy_false_diagnoses"):
            assert sum(cell[key] for cell in cells) == run["metrics"][key]
    counts = {**dashboard["observation_counts"]}
    assert counts.pop("input") == sum(counts.values())
    assert counts["duplicate"] and counts["stale_source_time"] and counts["after_cutoff"]
    write_exports(tmp_path, dashboard)
    for filename in ("portfolio-metrics.json", "portfolio-metrics.csv"):
        assert (tmp_path / filename).read_bytes() == (ROOT / "public/engineering" / filename).read_bytes()
    assert evaluate("test") == json.loads((ROOT / "public/engineering/portfolio-test.json").read_text())
