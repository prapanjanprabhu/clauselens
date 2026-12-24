"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { Occurrence, Verification } from "@/lib/types";

type Props = { documentId: string; onShow: (occurrence: Occurrence | null) => void };

export default function QuoteFinder({ documentId, onShow }: Props) {
  const [quote, setQuote] = useState("");
  const [result, setResult] = useState<Verification | null>(null);
  const [index, setIndex] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function check() {
    setBusy(true);
    setError(null);
    try {
      const next = await api.verifyQuote(documentId, quote);
      setResult(next);
      setIndex(0);
      onShow(next.occurrences[0] ?? null);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function step(delta: number) {
    const count = result!.occurrences.length;
    const next = (index + delta + count) % count;
    setIndex(next);
    onShow(result!.occurrences[next]);
  }

  const current = result?.occurrences[index];

  return (
    <div className="space-y-3 p-3 text-sm">
      <div>
        <h2 className="font-semibold">Verify a quote</h2>
        <p className="text-xs text-muted">
          Checks that the words appear exactly in this document. Line breaks and spacing are ignored.
        </p>
      </div>
      <textarea
        value={quote}
        onChange={(e) => setQuote(e.target.value)}
        rows={5}
        maxLength={2000}
        aria-label="Quote to verify"
        placeholder="Paste a sentence from the contract"
        className="w-full rounded-lg border border-line bg-panel p-2"
      />
      <button
        type="button"
        onClick={check}
        disabled={busy || !quote.trim()}
        className="rounded-lg bg-accent px-3 py-1.5 font-medium text-white disabled:opacity-50"
      >
        {busy ? "Checking…" : "Verify"}
      </button>
      {error && <p className="text-danger">{error}</p>}
      {result && !result.verified && (
        <p className="rounded-lg border border-line p-2 text-danger">
          {result.reason === "quote_too_short"
            ? "Too short to count as evidence. Use at least 8 characters."
            : "Not verified: these exact words are not in this document."}
        </p>
      )}
      {current && (
        <div className="space-y-2 rounded-lg border border-line p-2">
          <p className="font-medium text-ok">
            Verified{current.pages.length > 0 && `, page ${current.pages.join("–")}`}
          </p>
          <blockquote className="whitespace-pre-wrap border-l-2 border-accent pl-2">{current.text}</blockquote>
          {result!.occurrences.length > 1 && (
            <div className="flex items-center gap-2 text-xs">
              <button type="button" className="rounded border border-line px-2" onClick={() => step(-1)}>
                Previous
              </button>
              <span>
                Match {index + 1} of {result!.occurrences.length}
              </span>
              <button type="button" className="rounded border border-line px-2" onClick={() => step(1)}>
                Next
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
