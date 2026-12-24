# ClauseLens: design note

**How verification works.** The model must attach each quote to one document. The server holds
the quote back until it has found the same characters, in the same order, in that document's
extracted text. Spaces and line breaks are ignored (except inside numbers), a word hyphenated
across lines may be joined, and a match may not cut a word or number. There is no fuzzy
matching. Page numbers and highlight positions come from the stored text, never from the model.
A quote that is not found is removed and the reader is told.

**Where it can fail.** It proves the words are in the document, not that the sentence beside
them follows from them. The answer's own wording is unchecked. Ignoring spaces would accept
"now here" for "nowhere". Text that extraction misses or reorders (images, some multi-column
layouts, Word footnotes) cannot be verified, so a real clause may be rejected.

**Large documents.** Documents are split into overlapping passages. If they fit a 60,000
character budget, shared between the selected documents, all are sent. Otherwise keyword (BM25)
search picks them and the answer states how many were read. The model is told not to claim a
clause is absent unless it saw every passage; that rule rests on the prompt, not on code.

**Part C: agentic research.** I chose it because it addresses the weakness above: one keyword
search can miss a clause, while a model that can search again, open a section and list clauses
can follow a definition to another part of the contract. The loop works, shows each step,
validates tool calls and has hard caps. The hardest part was Gemini returning parallel tool
calls without an index, which glued their arguments together. It is slower than plain chat.

**Next.** Semantic search alongside keywords; a server check on "not found" claims when only
part was read; a test set of long, messy contracts; OCR for scanned pages.
