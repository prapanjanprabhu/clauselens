# ClauseLens

Contract analysis where every quote is checked against the source document by
deterministic code. Contract assistance, not legal advice.

**Live demo:** https://clauselens-kappa.vercel.app (the API sleeps when idle, so the first load can take about a minute).

> Work in progress. See [BUILD_CHECKLIST.md](BUILD_CHECKLIST.md) for what works today.

## Working now

- Upload PDF and DOCX, with progress, clear failures (scanned, encrypted, corrupt) and delete
- Private workspace per browser, without sign-up
- PDF and DOCX viewers
- Exact-quote verification with highlighting, across lines and pages, stepping through repeats

- Streaming chat over one to five documents, with Stop, coverage notes and saved history per document
- Citations that are verified by the server and jump to the highlighted text

- Clause-by-clause comparison: a plain-language summary, then added, removed and changed
  clauses ranked by significance

- Research mode: a bounded agent loop in which the model chooses tools, with a visible trace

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
apps\api\.venv\Scripts\python tests\e2e\compare.py
apps\api\.venv\Scripts\python tests\e2e\research.py  # calls the real model
```

![A verified quote highlighted across two pages](docs/screenshots/highlight-across-pages.png)

## How quote verification works

1. Text is extracted per PDF line (with character positions) or DOCX paragraph and table cell.
2. A canonical copy of the whole document is built: Unicode NFKC, straight quotes and
   hyphens, collapsed whitespace. Each canonical character remembers its source position.
3. A quote is accepted only if the same characters appear in the same order, case included,
   without starting or ending inside a word or number. Spaces and line breaks are ignored,
   because text extraction adds and removes them, except inside numbers ("1 100" is not
   "1100"). A hyphen that splits a word at a line end is optional. There is no fuzzy matching.
4. The response returns the document's own characters, page numbers and rectangles.

## How chat works

1. Each document is split into overlapping passages. If it fits the budget (60,000 characters
   shared between the selected documents) all of it is sent; otherwise keyword (BM25) search
   picks passages, and the answer says how many were read.
2. The model must attach `<cite doc="D1">` quotes. The server holds each one back until it has
   been checked against that one document. Failed quotes are dropped and reported.
3. The answer runs as a server task. A reload does not lose it, and Stop cancels the model
   request and keeps the partial text.

## How research mode works (Part C: agentic document research)

The model is given three tools, `search_document`, `get_section` and `list_clauses`, and chooses
which to call over several rounds. The server validates every name and argument (bad calls get a
structured error the model can react to), limits access to the chat's documents, and caps rounds
(`MAX_AGENT_ROUNDS`, default 5), calls per round (4) and total text read. At the cap the model
must answer without tools. Each execution is streamed to the screen and saved with the answer,
and final quotes go through the same verifier.

## How comparison works

Clauses are split on numbering and headings, then paired one-to-one by wording similarity,
title and number, so renumbering alone is not a change. A pair is ranked **high** when an
amount, percentage, time period, date, obligation word (shall, may, not), limiting word or
party reference differs. Other rewording is medium in sensitive clauses and low elsewhere.
It is rule-based and repeatable; no model is involved.

![Comparison of two synthetic contracts](docs/screenshots/comparison.png)

## Limits and security

- Uploads: 20 MB and 500 pages per file, 25 documents and 60 MB per browser, 300 MB in total.
- Rates: 10 uploads and 10 questions a minute per browser, with wider limits per network address.
- Files are checked by type, signature and ZIP expansion before parsing; text is always escaped.
- Every read is scoped to the browser's secret token; the API key stays on the server.

## Known limits

- Verification proves a quote is in the document, not that the sentence beside it follows from it.
- Keyword search can miss a clause that uses different words from the question.
- Comparison rules read English. A change of meaning with none of the signals above is ranked
  by wording similarity only. A clause that was split or merged shows as added and removed.

- No OCR: image-only pages are reported as unreadable.
- Multi-column layouts may be read in the wrong order.
- Ignoring spaces means a quote that differs only in word breaks ("now here" for "nowhere")
  is accepted. The text shown is always the document's own.
- Running headers, footers and page numbers are detected by position and repetition, and
  are left out of the search text.
- DOCX headers, footers, footnotes, comments and text boxes are not extracted.
- Extraction and rate counters live inside the API process, so run a single instance.
- The free demo host sleeps when idle and has little CPU: a 150-page PDF takes a while.
