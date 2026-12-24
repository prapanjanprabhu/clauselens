"use client";

import { useRef, useState } from "react";
import type { DocumentInfo } from "@/lib/types";

type Props = {
  documents: DocumentInfo[];
  loading: boolean;
  selectedId: string | null;
  uploading: boolean;
  scope: string[];
  onToggleScope: (id: string) => void;
  onSelect: (id: string) => void;
  onUpload: (files: File[]) => void;
  onDelete: (document: DocumentInfo) => void;
};

function statusText(d: DocumentInfo): string {
  if (d.status === "queued") return "Waiting to be processed";
  if (d.status === "extracting") {
    const unit = d.kind === "pdf" ? "page" : "section";
    return d.progress_total ? `Reading ${unit} ${d.progress_done} of ${d.progress_total}` : "Reading file";
  }
  if (d.status === "failed") return d.error ?? "Processing failed";
  return d.kind === "pdf" ? `${d.page_count} ${d.page_count === 1 ? "page" : "pages"}` : "Word document";
}

export default function DocumentLibrary(props: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="p-3">
        <button
          type="button"
          disabled={props.uploading}
          onClick={() => input.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            props.onUpload(Array.from(e.dataTransfer.files));
          }}
          className={`w-full rounded-lg border border-dashed px-3 py-4 text-sm font-medium transition-colors ${
            dragging ? "border-accent bg-accent/10" : "border-line hover:border-accent"
          } disabled:opacity-60`}
        >
          {props.uploading ? "Uploading…" : "Upload PDF or DOCX"}
          <span className="mt-1 block text-xs font-normal text-muted">Click or drop files. 20 MB each, 25 documents.</span>
        </button>
        <input
          ref={input}
          type="file"
          accept=".pdf,.docx"
          multiple
          hidden
          onChange={(e) => {
            props.onUpload(Array.from(e.target.files ?? []));
            e.target.value = "";
          }}
        />
      </div>

      <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto px-2 pb-3" aria-label="Your documents">
        {props.loading && <li className="px-2 text-sm text-muted">Loading documents…</li>}
        {!props.loading && props.documents.length === 0 && (
          <li className="px-2 text-sm text-muted">No documents yet.</li>
        )}
        {props.documents.map((d) => (
          <li
            key={d.id}
            className={`group flex items-start gap-1 rounded-lg border ${
              d.id === props.selectedId ? "border-accent bg-accent/10" : "border-transparent hover:bg-subtle"
            }`}
          >
            <input
              type="checkbox"
              className="mt-3 ml-2 accent-accent"
              aria-label={`Include ${d.filename} in chat`}
              title="Include in chat"
              checked={props.scope.includes(d.id)}
              disabled={d.status !== "ready" || (props.scope.length >= 5 && !props.scope.includes(d.id))}
              onChange={() => props.onToggleScope(d.id)}
            />
            <button type="button" onClick={() => props.onSelect(d.id)} className="min-w-0 flex-1 p-2 text-left">
              <span className="block truncate text-sm font-medium" title={d.filename}>
                {d.filename}
              </span>
              <span className={`block text-xs ${d.status === "failed" ? "text-danger" : "text-muted"}`}>
                {statusText(d)}
              </span>
              {d.status === "ready" && d.unreadable_pages.length > 0 && (
                <span className="block text-xs text-warn">
                  Incomplete: {d.unreadable_pages.length} image-only page(s) could not be read
                </span>
              )}
              {d.status === "extracting" && d.progress_total > 0 && (
                <progress
                  className="mt-1 h-1 w-full accent-accent"
                  max={d.progress_total}
                  value={d.progress_done}
                />
              )}
            </button>
            <button
              type="button"
              onClick={() => props.onDelete(d)}
              aria-label={`Delete ${d.filename}`}
              className="m-1 rounded px-2 py-1 text-xs text-muted hover:text-danger"
            >
              Delete
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
