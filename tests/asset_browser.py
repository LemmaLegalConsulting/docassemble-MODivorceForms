"""Run python tests/asset_browser.py OUTPUT_DIR after asset_review.py OUTPUT_DIR.

Requires markdown and Playwright with Chromium. Checks the actual interview
Markdown in a local page. The server's theme and edit actions aren't exercised.
"""

import json
from pathlib import Path
import sys

import markdown
from playwright.sync_api import sync_playwright, expect

STYLE = """
<style>
body {font:18px/1.5 system-ui;color:#172b40;margin:40px}
h1 {font-size:30px} small {color:#436278}
table {width:100%;border-collapse:collapse;margin-bottom:32px}
th,td {padding:12px;text-align:left;border-bottom:1px solid #cad6de}
th {background:#eaf2f6} a {color:#155987;font-size:15px}
</style>
"""


def render(page, folder, case):
    data = json.loads((folder / f"{case}.json").read_text())
    table = markdown.markdown(data["review"], extensions=["tables"])
    page.set_content(
        STYLE
        + f"<small>Local Docassemble fixture · {case} · fictional data</small><h1>Review all assets</h1>"
        + table
    )
    rows = page.locator("tbody tr")
    expected = {
        "control": [("Tools", "$300.00")],
        "other": [("Kiln", "$1,200.00")],
        "mixed": [
            ("Tools", "$300.00"),
            ("Kiln", "$1,200.00"),
            ("Example Credit Loan", "$240.00"),
        ],
    }
    expect(rows).to_have_count(len(expected[case]))
    for row, (label, amount) in zip(rows.all(), expected[case]):
        cells = row.get_by_role("cell")
        expect(cells.nth(0)).to_have_text(label)
        expect(cells.nth(1)).to_have_text(amount)
    if case == "mixed":
        expect(rows.last.get_by_role("cell").nth(2)).to_have_text("$20.00")
        expect(rows.last.get_by_role("cell").nth(3)).to_have_text("Kiln")
    page.screenshot(path=folder / f"{case}.png", full_page=True)


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(
            viewport={"width": 1200, "height": 360},
            device_scale_factor=1.5,
            offline=True,
        )
        for case in ("control", "other", "mixed"):
            render(page, Path(sys.argv[1]), case)
            print(case, "passed")
        browser.close()
