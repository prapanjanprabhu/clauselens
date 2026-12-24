# Build checklist

Status: ✅ done and tested · 🟡 built, not fully verified · ⬜ not started

| # | Requirement | Acceptance criteria | Code | Tests | Status |
|---|---|---|---|---|---|
| 1 | Scaffold, database, CI, health | `/health` checks the database; migrations apply | `apps/api`, `apps/web`, `docker-compose.yml` | `test_health` | 🟡 |
| 2 | Upload validation | Wrong type, fake, corrupt, encrypted, zip bomb rejected with a clear message | `services/validation.py` | `test_documents.py` | ✅ |
| 3 | Extraction | All pages; scanned PDF fails; mixed marked incomplete; DOCX tables and numbering | `services/*_extract.py` | `test_documents.py` | ✅ |
| 4 | Persistence, scope, delete | Survives restart; other sessions get 404; delete removes bytes and text | `routes/documents.py`, `services/processing.py` | `test_documents.py` | ✅ |
| 5 | Library and viewers | Upload, progress, open, delete; lazy PDF pages; safe DOCX rendering | `apps/web/components` | `tests/e2e/smoke.py` | ✅ |
| 6 | Quote verification | Exact spans; invented, altered and partial-number quotes rejected | `services/quote_verifier.py`, `normalization.py` | `test_quotes.py` | ✅ |
| 7 | Citation highlighting | Tracks source text across lines, pages, rotation, zoom; steps through repeats | `PdfViewer.tsx`, `DocxViewer.tsx` | `test_highlight_geometry.py`, `tests/e2e/smoke.py` | ✅ |
| 8 | Chunking and retrieval | Whole corpus indexed; coverage reported; absence never assumed | `services/chunker.py`, `retrieval.py` | `test_chat.py` | ✅ |
| 9 | Streaming chat with a real LLM | Verified citations only; stop keeps partial text after reload | `services/llm.py`, `generation.py` | `test_chat.py`, `tests/e2e/chat.py` | ✅ |
| 10 | Multi-document questions | Per-document retrieval and verification; labelled citations | `services/answering.py` | `test_chat.py`, `tests/e2e/chat.py` | ✅ |
| 11 | Contract comparison | Clause alignment; substantive changes ranked above wording | `services/clauses.py`, `comparison.py` | `test_comparison.py`, `tests/e2e/compare.py` | ✅ |
| 12 | Agentic research (Part C, option 2) | Validated tool calls, several rounds, hard cap, visible trace | `services/agent.py` | `test_agent.py`, `tests/e2e/research.py` | ✅ |
| 13 | UI polish and security | Responsive, keyboard use, rate limits, data notice | `limits.py`, `apps/web` | `test_limits.py`, browser tests | ✅ |
| 14 | Deploy | Live URL verified in a clean browser | Vercel, Render, Neon | browser tests against the live URL | ✅ |
| 15 | Submission | README with screenshots, half-page note, 3–5 minute video | `docs/` | | ⬜ |
