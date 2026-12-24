"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { Block, DocumentInfo, Occurrence } from "@/lib/types";
import DocumentLibrary from "./DocumentLibrary";
import DocxViewer from "./DocxViewer";
import QuoteFinder from "./QuoteFinder";

// PDF.js needs browser APIs, so it is never rendered on the server.
const PdfViewer = dynamic(() => import("./PdfViewer"), { ssr: false });

type Content = { id: string; pdf?: ArrayBuffer; blocks?: Block[] };

export default function Workspace() {
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [content, setContent] = useState<Content | null>(null);
  const [occurrence, setOccurrence] = useState<Occurrence | null>(null);

  const selected = documents.find((d) => d.id === selectedId) ?? null;
  const busy = documents.some((d) => d.status === "queued" || d.status === "extracting");

  const refresh = useCallback(async () => {
    try {
      setDocuments(await api.list());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    api
      .list()
      .then(setDocuments, (e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  // Poll only while something is still being processed.
  useEffect(() => {
    if (!busy) return;
    const timer = setInterval(refresh, 1000);
    return () => clearInterval(timer);
  }, [busy, refresh]);

  const readyKind = selected?.status === "ready" ? selected.kind : null;

  useEffect(() => {
    if (!selectedId || !readyKind) return;
    let cancelled = false;
    const load =
      readyKind === "pdf"
        ? api.file(selectedId).then((pdf) => ({ id: selectedId, pdf }))
        : api.blocks(selectedId).then((blocks) => ({ id: selectedId, blocks }));
    load.then(
      (next) => !cancelled && setContent(next),
      (e: Error) => !cancelled && setError(e.message),
    );
    return () => {
      cancelled = true;
    };
  }, [selectedId, readyKind]);

  function select(id: string) {
    setSelectedId(id);
    setOccurrence(null);
    setError(null);
  }

  async function upload(files: File[]) {
    if (!files.length) return;
    setUploading(true);
    setError(null);
    const failures: string[] = [];
    for (const file of files) {
      try {
        select((await api.upload(file)).id);
      } catch (e) {
        failures.push(`${file.name}: ${(e as Error).message}`);
      }
    }
    setUploading(false);
    setError(failures.join(" ") || null);
    await refresh();
  }

  async function remove(document: DocumentInfo) {
    if (!window.confirm(`Delete "${document.filename}"? This cannot be undone.`)) return;
    try {
      await api.remove(document.id);
      if (document.id === selectedId) setSelectedId(null);
    } catch (e) {
      setError((e as Error).message);
    }
    await refresh();
  }

  const shown = content && content.id === selectedId ? content : null;
  const rects = useMemo(() => occurrence?.rects ?? [], [occurrence]);
  const spans = useMemo(() => occurrence?.spans ?? [], [occurrence]);

  let viewer;
  if (!selected) viewer = <Message text="Upload or select a contract to view it here." />;
  else if (selected.status === "failed") viewer = <Message text={selected.error ?? "Processing failed."} />;
  else if (selected.status !== "ready") viewer = <Message text="Reading the document…" />;
  else if (shown?.pdf) viewer = <PdfViewer key={shown.id} data={shown.pdf} highlights={rects} />;
  else if (shown?.blocks) viewer = <DocxViewer key={shown.id} blocks={shown.blocks} highlights={spans} />;
  else viewer = <Message text="Opening…" />;

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-baseline gap-3 border-b border-line bg-panel px-4 py-2">
        <h1 className="text-lg font-semibold">ClauseLens</h1>
        <p className="text-xs text-muted">Contract assistance, not legal advice.</p>
      </header>
      {error && (
        <div role="alert" className="flex items-start gap-2 border-b border-line bg-danger/10 px-4 py-2 text-sm">
          <span className="flex-1">{error}</span>
          <button type="button" onClick={() => setError(null)} className="underline">
            Dismiss
          </button>
        </div>
      )}
      <main className="grid min-h-0 flex-1 grid-cols-1 grid-rows-[auto_minmax(24rem,1fr)_auto] overflow-y-auto lg:grid-cols-[18rem_1fr_20rem] lg:grid-rows-1 lg:overflow-hidden">
        <aside className="max-h-72 min-h-0 border-b border-line bg-panel lg:max-h-none lg:border-r lg:border-b-0">
          <DocumentLibrary
            documents={documents}
            loading={loading}
            uploading={uploading}
            selectedId={selectedId}
            onSelect={select}
            onUpload={upload}
            onDelete={remove}
          />
        </aside>
        <section className="min-h-0 min-w-0" aria-label="Document">
          {viewer}
        </section>
        <aside className="min-h-0 overflow-y-auto border-t border-line bg-panel lg:border-t-0 lg:border-l">
          {selected?.status === "ready" ? (
            <QuoteFinder key={selected.id} documentId={selected.id} onShow={setOccurrence} />
          ) : (
            <p className="p-3 text-sm text-muted">Open a processed document to verify quotes.</p>
          )}
        </aside>
      </main>
    </div>
  );
}

function Message({ text }: { text: string }) {
  return <p className="flex h-full items-center justify-center p-8 text-center text-sm text-muted">{text}</p>;
}
