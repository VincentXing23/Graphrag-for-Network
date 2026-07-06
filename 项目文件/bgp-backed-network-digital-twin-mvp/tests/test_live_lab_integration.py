from __future__ import annotations

import os
import subprocess
import time

import pytest

from src.collect import collect_live_from_frr
from src.explain import render_explanation

pytestmark = pytest.mark.live_lab


def test_live_lab_before_after_path_change():
    if os.environ.get("RUN_LIVE_LAB") != "1":
        pytest.skip("set RUN_LIVE_LAB=1 to run Docker/containerlab integration tests")

    _make("lab-up")
    try:
        before = _wait_for_path("before", ["r1", "r2", "r4"])
        _make("break-link")
        after = _wait_for_path("after", ["r1", "r3", "r4"])
        explanation = render_explanation(before, after, "r1", "10.4.0.0/24")
        assert "Link r2-r4 changed: up -> down" in explanation
        assert "r1 -> r3 -> r4" in explanation
    finally:
        subprocess.run(["make", "restore-link"], check=False)
        subprocess.run(["make", "lab-down"], check=False)


def _wait_for_path(snapshot_id: str, expected_path: list[str], attempts: int = 30):
    last_path = None
    for _ in range(attempts):
        snapshot = collect_live_from_frr(snapshot_id)
        route = _route_for_r1(snapshot)
        last_path = route.get("path_devices") if route else None
        if last_path == expected_path:
            return snapshot
        time.sleep(2)
    pytest.fail(f"expected r1 path {expected_path}, last observed {last_path}")


def _route_for_r1(snapshot):
    for route in snapshot.get("routes", []):
        if route.get("device") == "r1" and route.get("prefix") == "10.4.0.0/24" and route.get("best"):
            return route
    return None


def _make(target: str) -> None:
    subprocess.run(["make", target], check=True)
