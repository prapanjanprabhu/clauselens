import io
import zipfile

from .conftest import session
from .files import HEIGHT, encrypted, image_only_pdf, pdf, rotated, word

CLAUSE = ["12.1 The Supplier's liability shall not exceed", "AED 100,000 in aggregate."]


def upload(client, name, data, who="a"):
    return client.post("/api/documents", files={"file": (name, data)}, headers=session(who))


def ready(client, name, data, who="a"):
    response = upload(client, name, data, who)
    assert response.status_code == 202, response.text
    return client.get(f"/api/documents/{response.json()['id']}", headers=session(who)).json()


def verify(client, document_id, quote, who="a"):
    return client.post(
        f"/api/documents/{document_id}/verify-quote", json={"quote": quote}, headers=session(who)
    )


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/health/db").json() == {"status": "ok"}


def test_quote_across_two_pages_ignores_header_and_page_number(client):
    pages = [["Filler text for page one."]] * 3 + [["This obligation shall survive"], ["termination of this Agreement."]]
    document = ready(client, "a.pdf", pdf(pages, header="ACME MASTER AGREEMENT", numbered=True))
    result = verify(client, document["id"], "This obligation shall survive termination of this Agreement.").json()
    assert result["verified"]
    assert result["occurrences"][0]["pages"] == [4, 5]
    assert len(result["occurrences"][0]["rects"]) == 2


def test_unique_clause_on_page_150_is_found(client):
    pages = [[f"Section {n}. General provisions apply."] for n in range(1, 150)]
    pages.append(["The escrow agent is Falcon Trustees Limited."])
    document = ready(client, "long.pdf", pdf(pages))
    assert (document["status"], document["page_count"], document["progress_done"]) == ("ready", 150, 150)
    result = verify(client, document["id"], "The escrow agent is Falcon Trustees Limited.").json()
    assert result["occurrences"][0]["pages"] == [150]


def test_highlight_rectangle_tracks_the_text_position(client):
    document = ready(client, "c.pdf", pdf([CLAUSE]))
    [rect] = verify(client, document["id"], "AED 100,000 in aggregate.").json()["occurrences"][0]["rects"]
    # second line: drawn from x=72pt, baseline 116pt below the top of the page
    assert abs(rect["x0"] - 72 / 595.2756) < 0.005
    assert rect["top"] < 116 / HEIGHT < rect["bottom"] + 0.005


def test_rotated_page_keeps_coordinates_on_the_page(client):
    document = ready(client, "r.pdf", rotated(pdf([CLAUSE]), 180))
    assert document["status"] == "ready"
    for block in client.get(f"/api/documents/{document['id']}/blocks", headers=session()).json():
        assert block["text"]


def test_scanned_pdf_fails_clearly(client):
    document = ready(client, "scan.pdf", image_only_pdf())
    assert document["status"] == "failed"
    assert "scanned" in document["error"]


def test_mixed_pdf_is_ready_but_marked_incomplete(client):
    document = ready(client, "mixed.pdf", image_only_pdf([CLAUSE]))
    assert (document["status"], document["unreadable_pages"]) == ("ready", [2])


def test_encrypted_and_corrupt_pdfs_fail(client):
    assert "password" in ready(client, "e.pdf", encrypted(pdf([CLAUSE])))["error"]
    assert "damaged" in ready(client, "bad.pdf", b"%PDF-1.7 not really")["error"]


def test_invalid_uploads_are_rejected(client):
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", "0" * 20_000_000)
    for name, data in [("a.txt", b"hello"), ("a.pdf", b"hello"), ("a.docx", b"PK junk"), ("b.docx", bomb.getvalue())]:
        assert upload(client, name, data).status_code == 422, name


def test_docx_order_tables_numbering_and_quotes(client):
    document = ready(client, "s.docx", word())
    assert document["status"] == "ready"
    blocks = client.get(f"/api/documents/{document['id']}/blocks", headers=session()).json()
    assert [b["text"] for b in blocks] == [
        "Services Agreement",
        "1. Term",
        "2. Termination",
        "Liability cap",
        "AED 100,000",
        "Merged cell appears once",
        "Either party may terminate on thirty (30) days\u2019 written notice.",
    ]
    assert blocks[4]["cell"] == {"table": 0, "row": 0, "col": 1, "span": 1}
    assert blocks[5]["cell"] == {"table": 0, "row": 1, "col": 0, "span": 2}
    result = verify(client, document["id"], "terminate on thirty (30) days' written notice").json()
    assert result["occurrences"][0]["spans"][0]["block"] == 6


def test_empty_table_cells_keep_later_cells_in_their_column(client):
    import docx

    source = docx.Document()
    source.add_table(rows=1, cols=3).cell(0, 2).text = "Third column"
    out = io.BytesIO()
    source.save(out)
    document = ready(client, "t.docx", out.getvalue())
    [block] = client.get(f"/api/documents/{document['id']}/blocks", headers=session()).json()
    assert block["cell"]["col"] == 2


def test_other_sessions_cannot_see_or_delete_a_document(client):
    document = ready(client, "c.pdf", pdf([CLAUSE]), who="a")
    url = f"/api/documents/{document['id']}"
    for path in [url, url + "/file", url + "/blocks"]:
        assert client.get(path, headers=session("b")).status_code == 404
    assert verify(client, document["id"], "AED 100,000 in aggregate.", who="b").status_code == 404
    assert client.delete(url, headers=session("b")).status_code == 404
    assert client.get("/api/documents", headers=session("b")).json() == []
    assert client.get("/api/documents").status_code == 401


def test_delete_removes_bytes_and_text(client):
    from app.database import new_session
    from app.models import Block, DocumentFile

    document = ready(client, "c.pdf", pdf([CLAUSE]))
    assert client.delete(f"/api/documents/{document['id']}", headers=session()).status_code == 204
    with new_session() as db:
        assert db.query(Block).count() == 0
        assert db.query(DocumentFile).count() == 0


def test_interrupted_extraction_is_resumed_or_given_up(client):
    from app.database import new_session
    from app.models import Document
    from app.services import processing

    document = ready(client, "c.pdf", pdf([CLAUSE]))
    with new_session() as db:
        db.get(Document, document["id"]).status = "extracting"
        db.commit()
    processing.resume_unfinished()
    assert client.get(f"/api/documents/{document['id']}", headers=session()).json()["status"] == "ready"
    with new_session() as db:
        row = db.get(Document, document["id"])
        row.status, row.attempts = "extracting", 2
        db.commit()
    processing.resume_unfinished()
    assert client.get(f"/api/documents/{document['id']}", headers=session()).json()["status"] == "failed"
