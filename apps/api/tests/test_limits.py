from app import limits

from .conftest import session
from .files import pdf
from .test_documents import upload

SMALL = [["A short synthetic contract for testing limits."]]


def test_uploads_are_limited_per_session_and_the_reply_says_when_to_retry(client):
    data = pdf(SMALL)
    codes = [upload(client, "a.pdf", data).status_code for _ in range(11)]
    assert codes == [202] * 10 + [429]
    assert int(upload(client, "a.pdf", data).headers["retry-after"]) > 0
    assert upload(client, "a.pdf", data, who="b").status_code == 202


def test_new_session_tokens_do_not_escape_the_address_limit(client, monkeypatch):
    monkeypatch.setitem(limits.RULES, "upload_address", (2, 60))
    data = pdf(SMALL)
    codes = [upload(client, "a.pdf", data, who=who).status_code for who in "abc"]
    assert codes == [202, 202, 429]


def test_storage_caps(client, monkeypatch):
    data = pdf(SMALL)
    monkeypatch.setattr(limits, "MAX_SESSION_BYTES", len(data) + 10)
    assert upload(client, "a.pdf", data).status_code == 202
    assert upload(client, "b.pdf", data).status_code == 409
    monkeypatch.setattr(limits, "MAX_TOTAL_BYTES", len(data) + 10)
    assert upload(client, "c.pdf", data, who="b").status_code == 507


def test_oversized_request_is_refused_before_it_is_read(client):
    headers = {**session(), "Content-Length": str(100 * 1024 * 1024), "Origin": "http://localhost:3000"}
    response = client.post("/api/documents", content=b"", headers=headers)
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
