# ClauseLens

Contract analysis where every quote is checked against the source document by
deterministic code. Contract assistance, not legal advice.

> Work in progress. See [BUILD_CHECKLIST.md](BUILD_CHECKLIST.md) for what works today.

## Working now

- Upload PDF and DOCX, with progress, clear failures (scanned, encrypted, corrupt) and delete
- Private workspace per browser, without sign-up
- PDF and DOCX viewers
- Exact-quote verification with highlighting, across lines and pages, stepping through repeats

Not built yet: chat, multi-document questions, contract comparison, agent tools.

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

Open http://localhost:3000. Settings are listed in [.env.example](.env.example).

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
```

![A verified quote highlighted across two pages](docs/screenshots/highlight-across-pages.png)

## How quote verification works

1. Text is extracted per PDF line (with character positions) or DOCX paragraph and table cell.
2. A canonical copy of the whole document is built: Unicode NFKC, straight quotes and
   hyphens, collapsed whitespace. Each canonical character remembers its source position.
3. A quote is accepted only as an exact, case-sensitive substring that does not start or
   end inside a word or number. There is no fuzzy matching.
4. The response returns the document's own characters, page numbers and rectangles.

## Known limits

- No OCR: image-only pages are reported as unreadable.
- Multi-column layouts may be read in the wrong order.
- A word hyphenated at a line end keeps its hyphen ("termi-nation"), so the unhyphenated
  spelling is not matched.
- Running headers, footers and page numbers are detected by position and repetition, and
  are left out of the search text.
- DOCX headers, footers, footnotes, comments and text boxes are not extracted.
- Extraction runs inside the API process, so run a single instance.
