"""Browser check of chat against the real configured model. Synthetic contracts only.

Needs both servers running and LLM_API_KEY / LLM_MODEL set for the API.
    python tests/e2e/chat.py
The model's wording varies, so assertions cover what the server guarantees.
"""

import os
import tempfile
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from smoke import SHOTS, WEB, pdf  # same folder

OLD = [
    ["1. Liability", "The Supplier's total liability shall not exceed", "AED 100,000 in any contract year."],
    ["2. Termination", "Either party may terminate on thirty (30) days' written notice."],
]
NEW = [
    ["1. Liability", "The Supplier's total liability shall not exceed", "AED 1,000,000 in any contract year."],
    ["2. Termination", "Either party may terminate on ninety (90) days' written notice."],
]


def main() -> None:
    work = Path(tempfile.mkdtemp())
    (work / "agreement-2025.pdf").write_bytes(pdf(OLD, header="SYNTHETIC CONTRACT"))
    (work / "agreement-2026.pdf").write_bytes(pdf(NEW, header="SYNTHETIC CONTRACT"))

    errors: list[str] = []
    with sync_playwright() as playwright:
        channel = os.environ.get("E2E_BROWSER", "msedge")
        browser = playwright.chromium.launch(channel=None if channel == "chromium" else channel)
        page = browser.new_page(viewport={"width": 1500, "height": 900})
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(WEB)

        for name in ("agreement-2025.pdf", "agreement-2026.pdf"):
            page.locator("input[type=file]").set_input_files(work / name)
            box = page.get_by_label(f"Include {name} in chat")
            expect(box).to_be_enabled(timeout=30_000)
            expect(box).not_to_be_checked()
            box.check()
        expect(page.get_by_text("Asking about: agreement-2025.pdf, agreement-2026.pdf")).to_be_visible()

        question = page.get_by_label("Question")
        question.fill("What is the liability cap in each agreement, and how do they differ?")
        page.get_by_role("button", name="Ask").click()
        expect(page.get_by_role("button", name="Ask")).to_be_visible(timeout=120_000)
        cards = page.locator("[data-citation]")
        print("answer:", page.locator("[data-answer]").last.inner_text())
        expect(cards.filter(has_text="agreement-2025.pdf").first).to_be_visible()
        expect(cards.filter(has_text="agreement-2026.pdf").first).to_be_visible()
        cards.filter(has_text="agreement-2026.pdf").first.get_by_role("button").first.click()
        expect(page.locator("[data-highlight]").first).to_be_in_viewport()
        page.wait_for_timeout(800)
        page.screenshot(path=SHOTS / "chat-two-documents.png")

        question.fill("Explain every clause of both agreements in great detail.")
        page.get_by_role("button", name="Ask").click()
        page.get_by_role("button", name="Stop").click()
        expect(page.get_by_text("Stopped. This answer is incomplete.")).to_be_visible(timeout=30_000)

        page.reload()
        expect(page.get_by_text("Stopped. This answer is incomplete.")).to_be_visible(timeout=30_000)
        expect(page.locator("[data-citation]").first).to_be_visible()

        # History belongs to documents: a new one has none, and opening an old one restores it.
        (work / "unrelated.pdf").write_bytes(pdf([["1. Parking", "Two parking spaces are provided."]]))
        history = page.get_by_label("Chat history")
        page.locator("input[type=file]").set_input_files(work / "unrelated.pdf")
        expect(history.locator("option")).to_have_count(1, timeout=30_000)
        expect(page.locator("[data-citation]")).to_have_count(0)
        page.get_by_role("button", name="agreement-2025.pdf", exact=False).first.click()
        expect(history.locator("option")).to_have_count(2)
        expect(page.locator("[data-citation]").first).to_be_visible()

        for name in ("unrelated.pdf", "agreement-2025.pdf", "agreement-2026.pdf"):
            page.get_by_role("button", name=f"Delete {name}").click()
        expect(page.get_by_text("No documents yet.")).to_be_visible()
        browser.close()

    assert not errors, errors
    print("E2E chat test passed")


if __name__ == "__main__":
    main()
