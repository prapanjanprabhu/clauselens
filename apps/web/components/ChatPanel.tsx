"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { readEvents } from "@/lib/stream";
import type { Conversation, Coverage, DocumentInfo, Message, Occurrence, Segment } from "@/lib/types";
import AgentTrace from "./AgentTrace";
import CitationCard from "./CitationCard";

type Props = {
  documents: DocumentInfo[];
  scope: string[];
  conversationId: string | null;
  conversations: Conversation[];
  onConversation: (id: string | null) => void;
  onCreated: (conversation: Conversation) => void;
  onShow: (documentId: string, occurrence: Occurrence) => void;
};

const SUGGESTIONS = [
  "What is the liability cap?",
  "How much notice is needed to terminate?",
  "What are the payment terms?",
];

export default function ChatPanel(props: Props) {
  const { conversationId, scope } = props;
  const [loaded, setLoaded] = useState<{ id: string; messages: Message[] } | null>(null);
  const [live, setLive] = useState<Message | null>(null);
  const [liveId, setLiveId] = useState<string | null>(null); // the chat being answered
  const [question, setQuestion] = useState("");
  const [research, setResearch] = useState(false);
  const [status, setStatus] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement>(null);
  const stopRequested = useRef(false); // Stop may be pressed before the answer has an id

  const messages = loaded && loaded.id === conversationId ? loaded.messages : [];
  // Another chat may be open while an answer is still being written.
  const answering = sending && liveId === conversationId;
  const shown = live && answering ? [...messages, live] : messages;
  const streaming = sending || messages.some((m) => m.status === "streaming");
  const names = scope.map((id) => props.documents.find((d) => d.id === id)?.filename).filter(Boolean);

  const reload = useCallback(async (id: string) => {
    setLoaded({ id, messages: await api.messages(id) });
  }, []);

  useEffect(() => {
    if (!conversationId || answering) return;
    api.messages(conversationId).then(
      (next) => setLoaded({ id: conversationId, messages: next }),
      (e: Error) => setError(e.message),
    );
  }, [conversationId, answering, sending]);

  // After a page reload an answer may still be running on the server: follow it.
  const following = !sending && messages.some((m) => m.status === "streaming");
  useEffect(() => {
    if (!following || !conversationId) return;
    const timer = setInterval(() => reload(conversationId).catch(() => {}), 1000);
    return () => clearInterval(timer);
  }, [following, conversationId, reload]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "nearest" });
  }, [loaded, live]);

  async function send() {
    const content = question.trim();
    if (!content || !scope.length || streaming) return;
    setSending(true);
    setLiveId(conversationId);
    stopRequested.current = false;
    setError(null);
    setStatus("Sending");
    let id = conversationId;
    try {
      if (!id) {
        const created = await api.createConversation(scope, content);
        id = created.id;
        setLiveId(id);
        props.onCreated(created);
      }
      const response = await api.ask(id, content, research);
      setQuestion("");
      const user: Message = {
        id: "pending-question", role: "user", status: "complete",
        segments: [{ type: "text", text: content }], coverage: [], error: null,
      };
      const answer: Message = {
        id: "", role: "assistant", status: "streaming", segments: [], coverage: [], error: null,
      };
      setLoaded({ id, messages: [...(loaded?.id === id ? loaded.messages : []), user] });
      setLive({ ...answer });
      await readEvents(response, (event, data) => {
        if (event === "start") {
          answer.id = (data as { message_id: string }).message_id;
          if (stopRequested.current) api.cancel(answer.id).catch((e: Error) => setError(e.message));
        } else if (event === "status") setStatus((data as { message: string }).message);
        else if (event === "coverage") answer.coverage = (data as { documents: Coverage[] }).documents;
        else if (event === "delta") {
          const { text } = data as { text: string };
          const last = answer.segments.at(-1);
          answer.segments =
            last?.type === "text"
              ? [...answer.segments.slice(0, -1), { type: "text", text: last.text + text }]
              : [...answer.segments, { type: "text", text }];
        } else if (["citation", "rejected", "tool", "notice"].includes(event)) {
          answer.segments = [...answer.segments, data as Segment];
        }
        setLive({ ...answer });
      });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      if (id) await reload(id).catch(() => {});
      setLive(null);
      setSending(false);
      setStatus("");
    }
  }

  async function stop() {
    stopRequested.current = true;
    const running = live ?? messages.find((m) => m.status === "streaming");
    if (!running?.id) return;
    try {
      await api.cancel(running.id);
      if (conversationId && !sending) await reload(conversationId);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center gap-2 border-b border-line p-2 text-sm">
        <select
          aria-label="Chat history"
          value={conversationId ?? ""}
          disabled={sending}
          onChange={(e) => props.onConversation(e.target.value || null)}
          className="min-w-0 flex-1 rounded border border-line bg-panel px-2 py-1"
        >
          <option value="">New chat</option>
          {props.conversations.map((c) => (
            <option key={c.id} value={c.id}>
              {c.title || "Untitled chat"}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={() => props.onConversation(null)}
          disabled={sending}
          className="rounded border border-line px-2 py-1 disabled:opacity-50"
        >
          New
        </button>
      </div>
      <p className="border-b border-line px-3 py-1 text-xs text-muted">
        {names.length ? `Asking about: ${names.join(", ")}` : "Select a processed document to ask about."}
      </p>

      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-3 text-sm" aria-live="polite">
        {shown.length === 0 && (
          <div className="space-y-3">
            <p className="text-muted">
              Ask a question about your contracts. Tick several documents in the library to compare them. Questions and
              excerpts are sent to the AI provider configured on the server.
            </p>
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  onClick={() => setQuestion(suggestion)}
                  className="rounded-full border border-line px-3 py-1 text-xs hover:border-accent hover:bg-accent/10"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        )}
        {shown.map((m, i) =>
          m.role === "user" ? (
            <p key={`${m.id}-${i}`} className="ml-8 whitespace-pre-wrap rounded-lg bg-accent/10 p-2">
              {m.segments.map((s) => (s.type === "text" ? s.text : "")).join("")}
            </p>
          ) : (
            <Answer key={`${m.id}-${i}`} message={m} onShow={props.onShow} />
          ),
        )}
        {answering && status && <p className="text-xs text-muted">{status}…</p>}
        <div ref={bottom} />
      </div>

      {error && (
        <p role="alert" className="border-t border-line px-3 py-1 text-sm text-danger">
          {error}
        </p>
      )}
      <label className="flex items-center gap-2 border-t border-line px-3 pt-2 text-xs">
        <input type="checkbox" className="accent-accent" checked={research} onChange={(e) => setResearch(e.target.checked)} />
        Research mode: the AI searches and reads clauses step by step (slower)
      </label>
      <form
        className="flex items-end gap-2 p-2"
        onSubmit={(e) => {
          e.preventDefault();
          void send();
        }}
      >
        <textarea
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send();
            }
          }}
          rows={2}
          maxLength={2000}
          aria-label="Question"
          placeholder="What is the liability cap?"
          className="min-w-0 flex-1 resize-none rounded-lg border border-line bg-panel p-2 text-sm"
        />
        {streaming ? (
          <button type="button" onClick={stop} className="rounded-lg border border-danger px-3 py-2 text-sm text-danger">
            Stop
          </button>
        ) : (
          <button
            type="submit"
            disabled={!question.trim() || !scope.length}
            className="rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Ask
          </button>
        )}
      </form>
    </div>
  );
}

function Answer({ message, onShow }: { message: Message; onShow: Props["onShow"] }) {
  const cited = message.segments.some((s) => s.type === "citation");
  return (
    <article data-answer className="whitespace-pre-wrap">
      {message.segments.map((segment, i) => {
        if (segment.type === "text") return <span key={i}>{segment.text}</span>;
        if (segment.type === "citation") return <CitationCard key={i} citation={segment} onShow={onShow} />;
        if (segment.type === "tool") return <AgentTrace key={i} step={segment} />;
        if (segment.type === "notice") {
          return <p key={i} className="my-2 whitespace-normal text-xs text-warn">{segment.text}</p>;
        }
        return (
          <p key={i} className="my-2 whitespace-normal rounded-lg border border-dashed border-line p-2 text-xs text-warn">
            A quote proposed here was not found in {segment.filename ?? "any selected document"}, so it was removed.
          </p>
        );
      })}
      {message.status === "cancelled" && <p className="text-xs text-warn">Stopped. This answer is incomplete.</p>}
      {message.status === "error" && <p className="text-xs text-danger">{message.error}</p>}
      {message.status === "complete" && !cited && (
        <p className="mt-1 text-xs text-warn">No verified quote supports this answer.</p>
      )}
      {message.coverage.length > 0 && (
        <ul className="mt-2 whitespace-normal text-xs text-muted">
          {message.coverage.map((c) => (
            <li key={c.document_id}>
              {c.complete
                ? `Searched all of ${c.filename}.`
                : `Read ${c.passages_read} of ${c.passages_total} passages from ${c.filename}; the rest was not sent to the model.`}
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}
