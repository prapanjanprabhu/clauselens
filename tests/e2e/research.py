"""Browser check of research mode with the real model. Synthetic contracts only."""

import os
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from smoke import SHOTS, WEB, pdf  # same folder

CONTRACT = [
    ["1. Definitions. Cap Amount means the sum stated in clause 4.",
     "2. Liability. The Supplier's total liability is limited as set out in clause 3."],
    ["3. Limitation. The Supplier's total liability shall not exceed the Cap Amount."],
    ["4. Cap. The Cap Amount is AED 250,000 in any contract year."],
]


def main() -> None:
    work = Path(tempfile.mkdtemp())
    (work / "master-agreement.pdf").write_bytes(pdf(CONTRACT, header="SYNTHETIC CONTRACT"))
    errors: list[str] = []
    with sync_playwright() as playwright:
        channel = os.environ.get("E2E_BROWSER", "msedge")
        browser = playwright.chromium.launch(channel=None if channel == "chromium" else channel)
        page = browser.new_page(viewport={"width": 1500, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(WEB)
        page.locator("input[type=file]").set_input_files(work / "master-agreement.pdf")
        expect(page.get_by_label("Include master-agreement.pdf in chat")).to_be_enabled(timeout=90_000)

        page.get_by_label("Research mode").check()
        page.get_by_label("Question").fill(
            "What is the most the Supplier can be liable for? Follow every cross-reference.")
        page.get_by_role("button", name="Ask").click()
        expect(page.locator("[data-tool]").first).to_be_visible(timeout=60_000)
        expect(page.get_by_role("button", name="Ask")).to_be_visible(timeout=150_000)
        print("answer:", page.locator("[data-answer]").last.inner_text())
        expect(page.locator("[data-citation]").first).to_be_visible()
        expect(page.locator("[data-answer]").last).to_contain_text("250,000")
        page.locator("[data-citation]").last.get_by_role("button").first.click()
        expect(page.locator("[data-highlight]").first).to_be_in_viewport()
        page.wait_for_timeout(800)
        page.screenshot(path=SHOTS / "research-trace.png")

        page.reload()
        expect(page.locator("[data-tool]").first).to_be_visible(timeout=60_000)
        page.get_by_role("button", name="Delete master-agreement.pdf").click()
        expect(page.get_by_text("No documents yet.")).to_be_visible()
        browser.close()
    assert not errors, errors
    print("E2E research test passed")


if __name__ == "__main__":
    main()
