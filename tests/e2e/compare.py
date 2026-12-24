"""Browser check of contract comparison (no model needed). Synthetic contracts only."""

import os
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from smoke import SHOTS, WEB, pdf  # same folder

OLD = [[
    "1. Liability. The Supplier's total liability shall not exceed",
    "AED 100,000 in any contract year.",
    "2. Termination. Either party may terminate on thirty (30) days' written notice.",
    "3. Reports. The Supplier shall send a monthly report to the Customer.",
    "4. Parking. The Customer shall provide two parking spaces.",
]]
NEW = [[
    "1. Liability. The Supplier's total liability shall not exceed",
    "AED 1,000,000 in any contract year.",
    "2. Termination. Either party may terminate on ninety (90) days' written notice.",
    "3. Reports. The Supplier shall send a report every month to the Customer.",
    "4. Data Protection. Each party shall protect personal data it receives.",
]]


def main() -> None:
    work = Path(tempfile.mkdtemp())
    (work / "original.pdf").write_bytes(pdf(OLD))
    (work / "revised.pdf").write_bytes(pdf(NEW))
    errors: list[str] = []
    with sync_playwright() as playwright:
        channel = os.environ.get("E2E_BROWSER", "msedge")
        browser = playwright.chromium.launch(channel=None if channel == "chromium" else channel)
        page = browser.new_page(viewport={"width": 1500, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(WEB)
        for name in ("original.pdf", "revised.pdf"):
            page.locator("input[type=file]").set_input_files(work / name)
            expect(page.get_by_label(f"Include {name} in chat")).to_be_enabled(timeout=30_000)

        page.get_by_role("button", name="Compare", exact=True).click()
        page.get_by_label("Original contract").select_option(label="original.pdf")
        page.get_by_label("Revised contract").select_option(label="revised.pdf")
        page.get_by_role("button", name="Compare contracts").click()
        changes = page.locator("[data-change]")
        expect(changes).to_have_count(5)
        expect(page.get_by_role("region", name="Summary")).to_contain_text("amount changed from AED 100,000")
        expect(changes.first).to_contain_text("AED 100,000 → AED 1,000,000")
        changes.first.get_by_role("button", name="Show in document").nth(1).click()
        expect(page.locator("[data-highlight]")).to_have_count(2)
        page.wait_for_timeout(800)
        page.screenshot(path=SHOTS / "comparison.png")

        page.get_by_label("Filter by type").select_option("removed")
        expect(changes).to_have_count(1)
        expect(changes.first).to_contain_text("Parking")

        for name in ("original.pdf", "revised.pdf"):
            page.get_by_role("button", name=f"Delete {name}").click()
        expect(page.get_by_text("Upload two contracts to compare them.")).to_be_visible()
        browser.close()
    assert not errors, errors
    print("E2E compare test passed")


if __name__ == "__main__":
    main()
