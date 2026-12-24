from app.services.comparison import substantive_changes

from .conftest import session
from .files import pdf, word
from .test_documents import ready

OLD = [
    "1. Liability. The Supplier's total liability shall not exceed",
    "AED 100,000 in any contract year.",
    "2. Termination. Either party may terminate on thirty (30) days' written notice.",
    "3. Reports. The Supplier shall send a monthly report to the Customer.",
    "4. Parking. The Customer shall provide two parking spaces.",
]
NEW = [
    "1. Liability. The Supplier's total liability shall not exceed",
    "AED 1,000,000 in any contract year.",
    "2. Termination. Either party may terminate on ninety (90) days' written notice.",
    "3. Reports. The Supplier shall send a report every month to the Customer.",
    "4. Data Protection. Each party shall protect personal data it receives.",
]


def run(client, old, new, who="a"):
    return client.post("/api/compare", json={"old_id": old, "new_id": new}, headers=session(who))


def test_numbers_rank_above_rewording_and_clauses_are_added_and_removed(client):
    old = ready(client, "old.pdf", pdf([OLD]))["id"]
    new = ready(client, "new.pdf", pdf([NEW]))["id"]
    result = run(client, old, new).json()
    found = {(c["new"] or c["old"])["title"]: c for c in result["changes"]}

    cap = found["Liability"]
    assert (cap["type"], cap["significance"]) == ("changed", "high")
    assert cap["reasons"] == ["Amount changed: AED 100,000 \u2192 AED 1,000,000 (10\u00d7 higher)"]
    assert any(p["changed"] and "1,000,000" in p["text"] for p in cap["new"]["parts"])
    assert len(cap["old"]["location"]["rects"]) == 2  # both lines of the clause

    assert "30 days \u2192 90 days" in found["Termination"]["reasons"][0]
    assert found["Reports"]["significance"] == "low"
    assert found["Parking"]["type"] == "removed"
    assert found["Data Protection"]["type"] == "added"
    summary = " ".join(result["summary"])
    assert "Liability (clause 1): amount changed from AED 100,000 to AED 1,000,000 (10\u00d7 higher)." in summary
    assert "Data Protection (clause 4) was added." in summary
    assert "Parking (clause 4) was removed." in summary
    assert "1 clause was reworded" in summary
    levels = [c["significance"] for c in result["changes"]]
    assert levels == sorted(levels, key=["high", "medium", "low"].index)


def test_renumbering_alone_is_not_a_change(client):
    old = ready(client, "old.pdf", pdf([["1. Term. This agreement lasts two years."]]))["id"]
    new = ready(client, "new.pdf", pdf([["2. Term. This agreement lasts two years."]]))["id"]
    assert run(client, old, new).json() == {
        "unchanged": 1,
        "changes": [],
        "warnings": [],
        "summary": ["No differences were found between the two contracts."],
    }


def test_identical_word_files_and_access_control(client):
    old = ready(client, "a.docx", word())["id"]
    new = ready(client, "b.docx", word())["id"]
    assert run(client, old, new).json()["changes"] == []
    assert run(client, old, old).status_code == 422
    assert run(client, old, new, who="b").status_code == 404


def test_obligation_date_percentage_and_word_numbers_are_detected():
    reasons = " | ".join(
        substantive_changes(
            "The Customer shall pay 5% within fourteen days of 1 January 2026.",
            "The Customer may pay 8% within seven days of 1 March 2026.",
        )
    )
    for expected in ["5% \u2192 8%", "14 days \u2192 7 days", "1 january 2026 \u2192 1 march 2026", "shall \u2192 may"]:
        assert expected in reasons, expected
    assert substantive_changes("The fee is AED 2 million.", "The fee is AED 2,000,000.") == []
