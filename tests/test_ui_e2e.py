"""Optional browser UI checks (Playwright): screenshots + layout stability.

Run locally::

    set FINTS_LEDGER_E2E=1
    pip install playwright
    playwright install chromium
    pytest tests/test_ui_e2e.py -v

Screenshots are written under ``tmp_path / "screenshots"`` (pytest temp dir).
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("FINTS_LEDGER_E2E") != "1",
    reason="Set FINTS_LEDGER_E2E=1 and install Playwright (pip install playwright; playwright install chromium)",
)


def _minimal_config_yaml() -> str:
    return (
        "fints:\n"
        '  blz: "12345678"\n'
        '  endpoint: "https://bank.example/fints"\n'
        '  product_id: "prod-id"\n'
        "accounts:\n"
        '  - iban: "DE89370400440532013000"\n'
        '    label: "Test account"\n'
        "archive:\n"
        '  database: "var/data/transactions.db"\n'
        "analyzer:\n"
        '  host: "127.0.0.1"\n'
        "  port: 8050\n"
        '  invests_database: "var/data/invests.db"\n'
    )


def _wait_http_ok(url: str, timeout_s: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_s
    last: Exception | None = None
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                if r.status == 200:
                    return
        except (urllib.error.URLError, OSError) as exc:
            last = exc
            time.sleep(0.25)
    raise RuntimeError(f"Server did not become ready: {url} ({last!r})")


@pytest.fixture()
def playwright_instance():
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        yield p


def test_playwright_screenshots_and_tab_layout_stable(
    tmp_path: Path, playwright_instance
) -> None:
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(_minimal_config_yaml(), encoding="utf-8")
    (tmp_path / "var" / "data").mkdir(parents=True)
    (tmp_path / "var" / "logs").mkdir(parents=True)

    port = 19500 + (abs(hash(str(tmp_path))) % 800)
    bind = f"127.0.0.1:{port}"
    base_url = f"http://{bind}/"

    repo_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env["FINTS_LEDGER_HOME"] = str(tmp_path)
    env["FINTS_LEDGER_BIND"] = bind

    proc = subprocess.Popen(
        [sys.executable, str(repo_root / "fints-ledger.py")],
        cwd=str(repo_root),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        _wait_http_ok(base_url, timeout_s=45.0)

        shot_dir = tmp_path / "screenshots"
        shot_dir.mkdir(parents=True)

        browser = playwright_instance.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.goto(base_url, wait_until="load", timeout=60_000)
        page.wait_for_timeout(2500)

        page.screenshot(path=str(shot_dir / "01-transactions-tab.png"), full_page=True)

        page.evaluate(
            """() => {
              try { localStorage.setItem('fints-ledger-bs-theme', 'dark'); } catch (e) {}
              document.documentElement.setAttribute('data-bs-theme', 'dark');
            }"""
        )
        page.wait_for_timeout(800)

        tab_disp = page.evaluate(
            """() => {
              const el = document.getElementById('tabs-main');
              return el ? getComputedStyle(el).display : 'missing';
            }"""
        )
        assert tab_disp == "none", f"Bootstrap text tab row must be hidden, got display={tab_disp!r}"

        cell_color = page.evaluate(
            """() => {
              const c = document.querySelector(
                '.txn-data-table .dash-cell[data-dash-column="booking_date"]',
              );
              return c ? getComputedStyle(c).color : null;
            }"""
        )
        assert cell_color is not None, "expected transaction table cells"
        nums = [float(x) for x in re.findall(r"[\d.]+", str(cell_color))]
        assert len(nums) >= 3, cell_color
        lum = (0.2126 * nums[0] + 0.7152 * nums[1] + 0.0722 * nums[2]) / 255
        assert lum > 0.72, f"expected light cell text in dark mode, got {cell_color} (lum={lum})"

        page.locator(".txn-data-table").screenshot(path=str(shot_dir / "04-txn-table-dark-crop.png"))

        def _bbox(css: str) -> dict[str, float]:
            loc = page.locator(css).first
            loc.wait_for(state="visible", timeout=15_000)
            box = loc.bounding_box()
            assert box is not None
            return box

        sidebar_tx = _bbox(".analyzer-sidebar-col")
        toolbar_tx = _bbox(".time-range-filter-card")

        page.click("#sidebar-tab-bal")
        page.wait_for_timeout(2000)
        page.screenshot(path=str(shot_dir / "02-balance-tab.png"), full_page=True)

        sidebar_bal = _bbox(".analyzer-sidebar-col")
        toolbar_bal = _bbox(".time-range-filter-card")

        assert abs(sidebar_tx["x"] - sidebar_bal["x"]) <= 2.0, (
            f"sidebar x jump: tx={sidebar_tx['x']} bal={sidebar_bal['x']}"
        )
        assert abs(toolbar_tx["x"] - toolbar_bal["x"]) <= 2.0, (
            f"time toolbar x jump: tx={toolbar_tx['x']} bal={toolbar_bal['x']}"
        )
        assert abs(sidebar_tx["width"] - sidebar_bal["width"]) <= 4.0

        page.evaluate(
            """() => {
              try { localStorage.setItem('fints-ledger-bs-theme', 'light'); } catch (e) {}
              document.documentElement.setAttribute('data-bs-theme', 'light');
            }"""
        )
        page.reload(wait_until="load")
        page.wait_for_timeout(2000)
        page.click("#btn-theme-toggle")
        page.wait_for_timeout(600)
        page.screenshot(path=str(shot_dir / "03-after-theme-toggle-dark.png"), full_page=True)

        assert page.evaluate("() => document.documentElement.getAttribute('data-bs-theme')") == "dark"

        rgb = page.evaluate(
            """() => {
              const el = document.querySelector('.analyzer-icon-sidebar');
              if (!el) return null;
              return getComputedStyle(el).backgroundColor;
            }"""
        )
        assert rgb is not None

        nums = [float(x) for x in re.findall(r"[\d.]+", str(rgb))]
        assert len(nums) >= 3, rgb
        parts = [int(nums[0]), int(nums[1]), int(nums[2])]
        lum = (0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]) / 255
        assert lum < 0.45, f"sidebar expected dark background, got {rgb}"

        context.close()
        browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
