"""Run the real Props and OCR engines on synthetic data inside staging."""

import argparse
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import ExitStack
from io import BytesIO
import json
import os
from pathlib import Path
from threading import Barrier
from time import perf_counter
from unittest.mock import patch


CGROUP = Path("/sys/fs/cgroup")
ATHLETE = "Ivo Fixture"
PLAYER_ID = "9100000001"
PAIRS = 3


def fixture_image():
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1600, 1000), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=42)
    draw.text((60, 30), "POINTS", fill="black", font=font)
    for row in range(6):
        y = 120 + row * 100
        draw.text((60, y), ATHLETE, fill="black", font=font)
        draw.text((550, y), f"{'OVER' if row % 2 == 0 else 'UNDER'} {24 + row // 2}.5",
                  fill="black", font=font)
        draw.text((1330, y), "1.95", fill="black", font=font)
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def cgroup_value(name):
    return int((CGROUP / name).read_text().strip())


def cgroup_cpu_time():
    counters = dict(line.split() for line in (CGROUP / "cpu.stat").read_text().splitlines())
    return int(counters["usage_usec"])


def run_workload(measure_cgroup):
    import pandas as pd

    from bestbets_custom_screen import _research
    from core import normalize_logs
    from screenshot_import import read_screenshot

    catalogue = pd.DataFrame([{
        "PLAYER_ID": PLAYER_ID, "PLAYER_NAME": ATHLETE,
        "TEAM_ABBREVIATION": "BOS", "POSITION": "PG",
    }])
    history = normalize_logs(pd.DataFrame([{
        "PLAYER_ID": PLAYER_ID, "PLAYER_NAME": ATHLETE, "TEAM_ABBREVIATION": "BOS",
        "GAME_ID": str(9200000000 + index), "GAME_DATE": f"2026-10-{20 + index:02d}",
        "MIN": "32:30", "PTS": 20 + index, "REB": 5, "AST": 4, "FG3M": 2,
        "MATCHUP": "BOS vs. ATL",
    } for index in range(12)]))
    image = fixture_image()

    def props():
        result = _research(f"{ATHLETE} over 24.5 points")
        if result["market"] != "PTS" or len(result["games"]) != 12:
            raise RuntimeError("Synthetic Props did not return all 12 confirmed PTS games")

    def ocr():
        rows, _ = read_screenshot(image)
        if sorted(rows["Linia"].tolist()) != [24.5, 25.5, 26.5] or not rows["Zawodnik"].eq(ATHLETE).all():
            raise RuntimeError(f"OCR failed to identify the three fixture lines: {rows['Linia'].tolist()}")

    barrier = Barrier(PAIRS * 2 + 1, timeout=10)

    def timed(operation):
        barrier.wait()
        started = perf_counter()
        operation()
        return round((perf_counter() - started) * 1000, 2)

    with ExitStack() as stack:
        feeds = {
            "screenshot_ui._safe_catalog": lambda *_: (catalogue.copy(), {}),
            "screenshot_ui._cached_espn_player_season": lambda *_: (history.copy(), {"source": "workload-fixture"}),
            "mvp_app.get_schedule": lambda *_: (pd.DataFrame(), {}),
            "mvp_prop_ui.historical_espn_results": lambda *_: (pd.DataFrame(), []),
            "simulation_sources.historical_espn_results": lambda *_: (pd.DataFrame(), []),
            "team_logos.logo_data_uri": lambda *_: "",
        }
        for name, supplier in feeds.items():
            stack.enter_context(patch(name, side_effect=supplier))
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=PAIRS * 2))
        runs = {name: [pool.submit(timed, operation) for _ in range(PAIRS)]
                for name, operation in (("ocr", ocr), ("props", props))}
        before = cgroup_value("memory.peak") if measure_cgroup else None
        cpu_start = cgroup_cpu_time() if measure_cgroup else None
        started = perf_counter()
        barrier.wait()
        if measure_cgroup:
            peak = cgroup_value("memory.current")
            pending = [item for group in runs.values() for item in group]
            while pending:
                _, pending = wait(pending, timeout=0.025)
                peak = max(peak, cgroup_value("memory.current"))
        result = {f"{name}_ms": [item.result() for item in group] for name, group in runs.items()}
        elapsed = perf_counter() - started
        result["elapsed_ms"] = round(elapsed * 1000, 2)
        if measure_cgroup:
            result["app_cgroup"] = {
                "memory_peak_before_bytes": before,
                "memory_peak_after_bytes": cgroup_value("memory.peak"),
                "sampled_workload_peak_bytes": peak,
                "cpu_ms": round((cgroup_cpu_time() - cpu_start) / 1000, 2),
            }
    return result


if __name__ == "__main__":
    if os.environ.get("HOOPZARO_SELF_HOST_AUTH_FIXTURE") != "1":
        raise RuntimeError("Run the workload only in the isolated self-host fixture")
    parser = argparse.ArgumentParser()
    parser.add_argument("--measure-cgroup", action="store_true")
    print(json.dumps(run_workload(parser.parse_args().measure_cgroup), indent=2))
