"use client";

import { useState } from "react";
import type { Citation, Occurrence } from "@/lib/types";

type Props = { citation: Citation; onShow: (documentId: string, occurrence: Occurrence) => void };

/** Everything shown here came from the server's verifier, not from the model. */
export default function CitationCard({ citation, onShow }: Props) {
  const [index, setIndex] = useState(0);
  const count = citation.occurrences.length;
  const current = citation.occurrences[index];
  const where = current.pages.length ? `page ${current.pages.join("–")}` : "Word document";

  function go(next: number) {
    setIndex(next);
    onShow(citation.document_id, citation.occurrences[next]);
  }

  return (
    <div data-citation className="my-2 whitespace-normal rounded-lg border border-line bg-subtle/50 text-xs">
      <button
        type="button"
        onClick={() => onShow(citation.document_id, current)}
        className="block w-full rounded-lg p-2 text-left hover:bg-accent/10"
      >
        <span className="font-semibold text-ok">Verified quote</span>
        <span className="text-muted">
          {" "}
          · {citation.filename} · {where}
        </span>
        <span className="mt-1 block border-l-2 border-accent pl-2">{current.text}</span>
      </button>
      {count > 1 && (
        <div className="flex items-center gap-2 px-2 pb-2">
          <button type="button" className="rounded border border-line px-2" onClick={() => go((index + count - 1) % count)}>
            Previous
          </button>
          <span>
            Match {index + 1} of {count}
          </span>
          <button type="button" className="rounded border border-line px-2" onClick={() => go((index + 1) % count)}>
            Next
          </button>
        </div>
      )}
    </div>
  );
}
