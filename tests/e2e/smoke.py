"""Browser check of the real app: upload, view, verify a quote, highlight, delete.

Needs the API on :8000 and the web app on :3000. Run with the API virtualenv:
    pip install playwright
    python tests/e2e/smoke.py            # uses the installed Microsoft Edge
Set E2E_BROWSER=chromium after `playwright install chromium` on other systems.
"""

import os
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps" / "api"))
from tests.files import image_only_pdf, pdf, word  # noqa: E402  (synthetic contracts)

WEB = os.environ.get("E2E_WEB_URL", "http://localhost:3000")
SHOTS = ROOT / "docs" / "screenshots"


def main() -> None:
    work = Path(tempfile.mkdtemp())
    pages = [[f"Section {n}. General provisions apply to this agreement."] for n in range(1, 13)]
    pages[8] = ["9.1 The Supplier's total liability shall not exceed"]
    pages[9] = ["AED 100,000 in any contract year."]
    (work / "services-agreement.pdf").write_bytes(pdf(pages, header="SYNTHETIC CONTRACT", numbered=True))
    (work / "side-letter.docx").write_bytes(word())
    (work / "scanned.pdf").write_bytes(image_only_pdf())

    errors: list[str] = []
    with sync_playwright() as playwright:
        channel = os.environ.get("E2E_BROWSER", "msedge")
        browser = playwright.chromium.launch(channel=None if channel == "chromium" else channel)
        page = browser.new_page(viewport={"width": 1400, "height": 850})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(WEB)
        upload = page.locator("input[type=file]")

        upload.set_input_files(work / "scanned.pdf")
        expect(page.get_by_text("scanned or image-only").first).to_be_visible(timeout=30_000)

        upload.set_input_files(work / "services-agreement.pdf")
        expect(page.locator("[data-page='1'] canvas")).to_be_visible(timeout=30_000)
        rendered = page.locator("canvas").count()
        assert rendered < 12, f"expected lazy rendering, {rendered} pages were drawn"

        page.get_by_text("Find an exact quote").click()
        quote = page.get_by_label("Quote to verify")
        quote.fill("The Supplier's total liability shall not exceed AED 100,000 in any contract year.")
        page.get_by_role("button", name="Verify").click()
        expect(page.get_by_text("Verified, page 9–10")).to_be_visible()
        expect(page.locator("[data-highlight]")).to_have_count(2)
        expect(page.locator("[data-page='9'] canvas")).to_be_visible()
        expect(page.locator("[data-page='9'] [data-highlight]")).to_be_in_viewport()
        page.wait_for_timeout(800)
        page.screenshot(path=SHOTS / "highlight-across-pages.png")

        quote.fill("The Supplier's total liability shall not exceed AED 900,000")
        page.get_by_role("button", name="Verify").click()
        expect(page.get_by_text("Not verified")).to_be_visible()
        expect(page.locator("[data-highlight]")).to_have_count(0)

        upload.set_input_files(work / "side-letter.docx")
        expect(page.get_by_role("cell", name="AED 100,000")).to_be_visible(timeout=30_000)
        page.get_by_text("Find an exact quote").click()
        quote = page.get_by_label("Quote to verify")
        quote.fill("terminate on thirty (30) days' written notice")
        page.get_by_role("button", name="Verify").click()
        expect(page.locator("[data-highlight]")).to_have_text("terminate on thirty (30) days’ written notice")
        page.screenshot(path=SHOTS / "docx-highlight.png")

        page.reload()
        expect(page.get_by_role("button", name="Delete side-letter.docx")).to_be_visible()
        for name in ("side-letter.docx", "services-agreement.pdf", "scanned.pdf"):
            page.get_by_role("button", name=f"Delete {name}").click()
        expect(page.get_by_text("No documents yet.")).to_be_visible()
        browser.close()

    assert not errors, errors
    print("E2E smoke test passed")


if __name__ == "__main__":
    main()
