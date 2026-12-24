"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { Change, ClauseSide, Comparison, DocumentInfo, Occurrence } from "@/lib/types";

type Props = {
  documents: DocumentInfo[];
  onShow: (documentId: string, occurrence: Occurrence) => void;
};

const LEVELS = { high: "text-danger border-danger", medium: "text-warn border-warn", low: "text-muted border-line" };

export default function ComparisonPanel({ documents, onShow }: Props) {
  const ready = documents.filter((d) => d.status === "ready");
  const [oldId, setOldId] = useState("");
  const [newId, setNewId] = useState("");
  const [result, setResult] = useState<{ old: string; new: string; data: Comparison } | null>(null);
  const [type, setType] = useState("all");
  const [level, setLevel] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // A deleted document takes its selection and results with it.
  const exists = (id: string) => ready.some((d) => d.id === id);
  const current = result && exists(result.old) && exists(result.new) ? result : null;

  async function run() {
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult({ old: oldId, new: newId, data: await api.compare(oldId, newId) });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const picker = (label: string, value: string, set: (id: string) => void) => (
    <label className="min-w-0 flex-1 text-xs text-muted">
      {label}
      <select
        aria-label={`${label} contract`}
        value={exists(value) ? value : ""}
        onChange={(e) => set(e.target.value)}
        className="mt-1 block w-full rounded border border-line bg-panel px-2 py-1 text-sm text-inherit"
      >
        <option value="">Choose a document</option>
        {ready.map((d) => (
          <option key={d.id} value={d.id}>
            {d.filename}
          </option>
        ))}
      </select>
    </label>
  );

  const shown = current?.data.changes.filter(
    (c) => (type === "all" || c.type === type) && (level === "all" || c.significance === level),
  );
  const count = (t: Change["type"]) => current!.data.changes.filter((c) => c.type === t).length;

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex flex-wrap items-end gap-2 border-b border-line p-2">
        {picker("Original", oldId, setOldId)}
        {picker("Revised", newId, setNewId)}
        <button
          type="button"
          onClick={run}
          disabled={busy || !exists(oldId) || !exists(newId) || oldId === newId}
          className="rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
        >
          {busy ? "Comparing…" : "Compare contracts"}
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-3 text-sm">
        {error && <p role="alert" className="text-danger">{error}</p>}
        {!current && !error && (
          <p className="text-muted">
            {ready.length < 2 ? "Upload two contracts to compare them." : "Choose the original and the revised contract."}
          </p>
        )}
        {current && shown && (
          <>
            <p className="mb-2">
              {count("changed")} changed, {count("added")} added, {count("removed")} removed,{" "}
              {current.data.unchanged} unchanged.
            </p>
            {current.data.summary && (
              <section aria-label="Summary" className="mb-3 rounded-lg border border-line bg-subtle/60 p-3">
                <h2 className="mb-1 font-semibold">What changed</h2>
                <ul className="list-inside list-disc space-y-1">
                  {current.data.summary.map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </section>
            )}
            {current.data.warnings.map((w) => (
              <p key={w} className="text-warn">{w}</p>
            ))}
            <div className="mb-3 flex gap-2">
              <select aria-label="Filter by type" value={type} onChange={(e) => setType(e.target.value)} className="rounded border border-line bg-panel px-2 py-1">
                <option value="all">All types</option>
                <option value="changed">Changed</option>
                <option value="added">Added</option>
                <option value="removed">Removed</option>
              </select>
              <select aria-label="Filter by significance" value={level} onChange={(e) => setLevel(e.target.value)} className="rounded border border-line bg-panel px-2 py-1">
                <option value="all">All significance</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            {shown.length === 0 && <p className="text-muted">No differences match these filters.</p>}
            <ul className="space-y-3">
              {shown.map((c, i) => (
                <li key={i} data-change className="rounded-lg border border-line p-2">
                  <p className="mb-1 flex items-center gap-2">
                    <span className={`rounded border px-1.5 text-xs uppercase ${LEVELS[c.significance]}`}>
                      {c.significance}
                    </span>
                    <span className="font-semibold capitalize">{c.type}</span>
                    <span className="truncate">{heading(c.new ?? c.old!)}</span>
                  </p>
                  <ul className="mb-2 list-inside list-disc text-xs">
                    {c.reasons.map((r) => (
                      <li key={r}>{r}</li>
                    ))}
                  </ul>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <Side label="Original" side={c.old} mark="bg-red-500/20" onShow={(o) => onShow(current.old, o)} />
                    <Side label="Revised" side={c.new} mark="bg-green-500/25" onShow={(o) => onShow(current.new, o)} />
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </div>
  );
}

function heading(side: ClauseSide): string {
  return [side.number, side.title].filter(Boolean).join(" ");
}

type SideProps = { label: string; side: ClauseSide | null; mark: string; onShow: (o: Occurrence) => void };

function Side({ label, side, mark, onShow }: SideProps) {
  if (!side) {
    return <div className="rounded border border-dashed border-line p-2 text-xs text-muted">Not in the {label.toLowerCase()} contract.</div>;
  }
  const pages = side.location.pages;
  return (
    <div className="rounded bg-subtle/60 p-2 text-xs">
      <p className="mb-1 flex justify-between gap-2 text-muted">
        <span>
          {label}
          {pages.length > 0 && ` · page ${pages.join("–")}`}
        </span>
        <button type="button" className="underline" onClick={() => onShow(side.location)}>
          Show in document
        </button>
      </p>
      <p className="max-h-48 overflow-y-auto">
        {side.parts.map((p, i) => (
          <span key={i}>
            {p.changed ? <mark className={`${mark} text-inherit`}>{p.text}</mark> : p.text}{" "}
          </span>
        ))}
      </p>
    </div>
  );
}
