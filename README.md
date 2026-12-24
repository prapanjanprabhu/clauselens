# ClauseLens

Contract analysis where every quote is checked against the source document by
deterministic code. Contract assistance, not legal advice.

> Work in progress. See [BUILD_CHECKLIST.md](BUILD_CHECKLIST.md) for what works today.

## Working now

- Upload PDF and DOCX, with progress, clear failures (scanned, encrypted, corrupt) and delete
- Private workspace per browser, without sign-up
- PDF and DOCX viewers
- Exact-quote verification with highlighting, across lines and pages, stepping through repeats

- Streaming chat over one to five documents, with Stop, saved history and coverage notes
- Citations that are verified by the server and jump to the highlighted text

Not built yet: clause-by-clause contract comparison and agent tools.

## Run locally

Needs Docker, Python 3.12 and Node 22. Commands are for PowerShell.

```powershell
docker compose up -d --wait db

cd apps/api
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\alembic upgrade head
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```powershell
cd apps/web
npm ci
npm run dev
```

Open http://localhost:3000. Settings are listed in [.env.example](.env.example). For chat, copy
it to `.env` and set `LLM_API_KEY` (any OpenAI-compatible provider; the defaults point at Gemini).
Questions and contract excerpts are sent to that provider.

## Test

```powershell
cd apps/api
.venv\Scripts\python -m pytest -q          # SQLite
docker compose exec db createdb -U clauselens clauselens_test
$env:TEST_DATABASE_URL = "postgresql+psycopg://clauselens:clauselens@localhost:5433/clauselens_test"
.venv\Scripts\python -m pytest -q          # Postgres; drops and recreates tables
```

Browser test (both servers running, uses the installed Microsoft Edge):

```powershell
apps\api\.venv\Scripts\pip install playwright
apps\api\.venv\Scripts\python tests\e2e\smoke.py
apps\api\.venv\Scripts\python tests\e2e\chat.py    # calls the real model
```

![A verified quote highlighted across two pages](docs/screenshots/highlight-across-pages.png)

## How quote verification works

1. Text is extracted per PDF line (with character positions) or DOCX paragraph and table cell.
2. A canonical copy of the whole document is built: Unicode NFKC, straight quotes and
   hyphens, collapsed whitespace. Each canonical character remembers its source position.
3. A quote is accepted only as an exact, case-sensitive substring that does not start or
   end inside a word or number. There is no fuzzy matching.
4. The response returns the document's own characters, page numbers and rectangles.

## How chat works

1. Each document is split into overlapping passages. If it fits the budget (60,000 characters
   shared between the selected documents) all of it is sent; otherwise keyword (BM25) search
   picks passages, and the answer says how many were read.
2. The model must attach `<cite doc="D1">` quotes. The server holds each one back until it has
   been checked against that one document. Failed quotes are dropped and reported.
3. The answer runs as a server task. A reload does not lose it, and Stop cancels the model
   request and keeps the partial text.

## Known limits

- Verification proves a quote is in the document, not that the sentence beside it follows from it.
- Keyword search can miss a clause that uses different words from the question.

- No OCR: image-only pages are reported as unreadable.
- Multi-column layouts may be read in the wrong order.
- A word hyphenated at a line end keeps its hyphen ("termi-nation"), so the unhyphenated
  spelling is not matched.
- Running headers, footers and page numbers are detected by position and repetition, and
  are left out of the search text.
- DOCX headers, footers, footnotes, comments and text boxes are not extracted.
- Extraction runs inside the API process, so run a single instance.
