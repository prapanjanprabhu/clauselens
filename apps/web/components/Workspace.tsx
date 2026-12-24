"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { Block, Conversation, DocumentInfo, Occurrence } from "@/lib/types";
import ChatPanel from "./ChatPanel";
import ComparisonPanel from "./ComparisonPanel";
import DocumentLibrary from "./DocumentLibrary";
import DocxViewer from "./DocxViewer";
import QuoteFinder from "./QuoteFinder";

// PDF.js needs browser APIs, so it is never rendered on the server.
const PdfViewer = dynamic(() => import("./PdfViewer"), { ssr: false });

type Content = { id: string; pdf?: ArrayBuffer; blocks?: Block[] };

export default function Workspace() {
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [slow, setSlow] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [content, setContent] = useState<Content | null>(null);
  const [target, setTarget] = useState<{ documentId: string; occurrence: Occurrence } | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [ticked, setTicked] = useState<string[]>([]);
  const [mode, setMode] = useState<"chat" | "compare">("chat");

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
    api.conversations().then(
      (list) => {
        setConversations(list);
        // Reopen the latest chat so a reload keeps the history in view.
        if (list[0]) {
          setConversationId(list[0].id);
          setTicked(list[0].document_ids);
          setSelectedId(list[0].document_ids[0]);
        }
      },
      (e: Error) => setError(e.message),
    );
  }, []);

  // The free server sleeps when idle; say so instead of looking frozen.
  useEffect(() => {
    if (!loading) return;
    const timer = setTimeout(() => setSlow(true), 3000);
    return () => clearTimeout(timer);
  }, [loading]);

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

  function view(id: string) {
    setSelectedId(id);
    setTarget(null);
    setError(null);
  }

  // Opening a document brings back its own chat.
  function select(id: string) {
    view(id);
    const current = conversations.find((c) => c.id === conversationId);
    // Keep a chat that covers this document, and a new multi-document selection.
    if (current?.document_ids.includes(id) || (!current && ticked.length)) return;
    const latest = conversations.find((c) => c.document_ids.includes(id));
    setConversationId(latest?.id ?? null);
    setTicked(latest?.document_ids ?? []);
  }

  function showQuote(documentId: string, occurrence: Occurrence) {
    setSelectedId(documentId);
    setTarget({ documentId, occurrence: { ...occurrence } });
  }

  function openConversation(id: string | null) {
    setConversationId(id);
    const found = conversations.find((c) => c.id === id);
    if (found) {
      setTicked(found.document_ids);
      if (!selectedId || !found.document_ids.includes(selectedId)) view(found.document_ids[0]);
    }
  }

  // A conversation keeps its documents, so changing the ticks starts a new one.
  function toggleScope(id: string) {
    setTicked((current) => (current.includes(id) ? current.filter((x) => x !== id) : [...current, id]));
    setConversationId(null);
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
    if (!window.confirm(`Delete "${document.filename}"? Chats that used it are deleted too. This cannot be undone.`)) return;
    try {
      await api.remove(document.id);
      if (document.id === selectedId) setSelectedId(null);
      setTicked((current) => current.filter((x) => x !== document.id));
      const remaining = await api.conversations();
      setConversations(remaining);
      if (!remaining.some((c) => c.id === conversationId)) setConversationId(null);
    } catch (e) {
      setError((e as Error).message);
    }
    await refresh();
  }

  const shown = content && content.id === selectedId ? content : null;
  const occurrence = target && target.documentId === selectedId ? target.occurrence : null;
  const rects = useMemo(() => occurrence?.rects ?? [], [occurrence]);
  const spans = useMemo(() => occurrence?.spans ?? [], [occurrence]);
  // With nothing ticked, questions are about the open document.
  const scope = ticked.length ? ticked : selected?.status === "ready" ? [selected.id] : [];

  let viewer;
  if (!selected) viewer = <Welcome />;
  else if (selected.status === "failed") viewer = <Message text={selected.error ?? "Processing failed."} />;
  else if (selected.status !== "ready") viewer = <Message text="Reading the document…" />;
  else if (shown?.pdf) viewer = <PdfViewer key={shown.id} data={shown.pdf} highlights={rects} />;
  else if (shown?.blocks) viewer = <DocxViewer key={shown.id} blocks={shown.blocks} highlights={spans} />;
  else viewer = <Message text="Opening…" />;

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center gap-3 border-b border-line bg-panel px-4 py-2 shadow-sm">
        <span aria-hidden className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-sm font-bold text-white">
          CL
        </span>
        <div>
          <h1 className="text-base leading-tight font-semibold">ClauseLens</h1>
          <p className="text-xs text-muted">Every quote checked against your contract. Not legal advice.</p>
        </div>
        <nav className="ml-auto flex gap-1 text-sm" aria-label="Mode">
          {(["chat", "compare"] as const).map((m) => (
            <button
              key={m}
              type="button"
              aria-pressed={mode === m}
              onClick={() => setMode(m)}
              className={`rounded px-3 py-1 ${mode === m ? "bg-accent text-white" : "border border-line"}`}
            >
              {m === "chat" ? "Chat" : "Compare"}
            </button>
          ))}
        </nav>
      </header>
      {loading && slow && (
        <p role="status" className="border-b border-line bg-warn/10 px-4 py-2 text-sm">
          Waking up the server. The free demo sleeps when idle, so this can take up to a minute.
        </p>
      )}
      {error && (
        <div role="alert" className="flex items-start gap-2 border-b border-line bg-danger/10 px-4 py-2 text-sm">
          <span className="flex-1">{error}</span>
          <button type="button" onClick={() => setError(null)} className="underline">
            Dismiss
          </button>
        </div>
      )}
      <main className={`grid min-h-0 flex-1 grid-cols-1 grid-rows-[auto_32rem_36rem] overflow-y-auto lg:grid-rows-1 lg:overflow-hidden ${
          mode === "chat"
            ? "lg:grid-cols-[16rem_minmax(20rem,1fr)_minmax(0,1.15fr)]"
            : "lg:grid-cols-[16rem_minmax(0,1.7fr)_minmax(0,1fr)]"
        }`}>
        <aside className="max-h-72 min-h-0 border-b border-line bg-panel lg:max-h-none lg:border-r lg:border-b-0">
          <DocumentLibrary
            documents={documents}
            loading={loading}
            uploading={uploading}
            selectedId={selectedId}
            scope={ticked}
            onToggleScope={toggleScope}
            onSelect={select}
            onUpload={upload}
            onDelete={remove}
          />
        </aside>
        <section className="min-h-0 min-w-0 border-b border-line bg-panel lg:border-r lg:border-b-0" aria-label={mode === "chat" ? "Chat" : "Comparison"}>
          {/* kept mounted so switching tabs does not lose the comparison or a running answer */}
          <div className={mode === "compare" ? "h-full" : "hidden"}>
            <ComparisonPanel documents={documents} onShow={showQuote} />
          </div>
          <div className={mode === "chat" ? "h-full" : "hidden"}>
          <ChatPanel
            documents={documents}
            scope={scope}
            conversationId={conversationId}
            conversations={conversations.filter(
              (c) => !selectedId || c.id === conversationId || c.document_ids.includes(selectedId),
            )}
            onConversation={openConversation}
            onCreated={(c) => {
              setConversations((list) => [c, ...list]);
              setConversationId(c.id);
              setTicked(c.document_ids);
            }}
            onShow={showQuote}
          />
          </div>
        </section>
        <div className="flex min-h-0 min-w-0 flex-col">
          {selected?.status === "ready" && (
            <details className="max-h-[60%] overflow-y-auto border-b border-line bg-panel">
              <summary className="cursor-pointer px-3 py-2 text-sm font-medium">Find an exact quote</summary>
              <QuoteFinder
                key={selected.id}
                documentId={selected.id}
                onShow={(o) => (o ? showQuote(selected.id, o) : setTarget(null))}
              />
            </details>
          )}
          <section className="min-h-0 flex-1" aria-label="Document">
            {viewer}
          </section>
        </div>
      </main>
    </div>
  );
}

function Welcome() {
  const steps = [
    ["1. Upload", "Add PDF or Word contracts from the panel on the left."],
    ["2. Ask", "Tick the contracts and ask a question. Click a quote to see it highlighted."],
    ["3. Compare", "Use Compare to see what changed between two versions."],
  ];
  return (
    <div className="flex h-full items-center justify-center bg-subtle p-6">
      <ol className="w-full max-w-sm space-y-3">
        {steps.map(([title, text]) => (
          <li key={title} className="rounded-lg border border-line bg-panel p-3 text-sm">
            <span className="font-semibold">{title}</span>
            <span className="mt-1 block text-muted">{text}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

function Message({ text }: { text: string }) {
  return <p className="flex h-full items-center justify-center p-8 text-center text-sm text-muted">{text}</p>;
}
