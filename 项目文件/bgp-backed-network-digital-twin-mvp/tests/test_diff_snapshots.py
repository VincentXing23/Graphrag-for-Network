from pathlib import Path
import subprocess
import sys

from src.diff_snapshots import diff_links, diff_routes
from src.explain import load_snapshot


def test_diff_links_detects_r2_r4_down():
    before = load_snapshot("data/snapshot_before.json")
    after = load_snapshot("data/snapshot_after.json")
    assert {c["id"]: (c["before"], c["after"]) for c in diff_links(before, after)}["r2-r4"] == ("up", "down")


def test_diff_routes_detects_path_change():
    before = load_snapshot("data/snapshot_before.json")
    after = load_snapshot("data/snapshot_after.json")
    changes = diff_routes(before, after)
    assert changes[0]["before_path"] == ["r1", "r2", "r4"]
    assert changes[0]["after_path"] == ["r1", "r3", "r4"]
    assert changes[0]["reachable"] is True
    assert changes[0]["before_freshness"] == "fresh"
    assert changes[0]["after_freshness"] == "fresh"


def test_demo_runs():
    repo_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-m", "src.demo"],
        capture_output=True,
        text=True,
        check=True,
        cwd=repo_root,
    )
    assert "link r2-r4: up -> down" in result.stdout
    assert "r1 -> r3 -> r4" in result.stdout
