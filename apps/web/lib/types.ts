export type DocumentInfo = {
  id: string;
  filename: string;
  kind: "pdf" | "docx";
  size_bytes: number;
  status: "queued" | "extracting" | "ready" | "failed";
  error: string | null;
  page_count: number | null;
  progress_done: number;
  progress_total: number;
  unreadable_pages: number[];
  created_at: string;
};

export type Block = {
  ordinal: number;
  kind: "line" | "paragraph";
  page_number: number | null;
  text: string;
  heading: number | null;
  cell: { table: number; row: number; col: number; span: number } | null;
};

/** Fractions of the displayed page, origin top-left. */
export type Rect = { page: number; x0: number; x1: number; top: number; bottom: number };

/** Offsets count Unicode code points, not UTF-16 units. */
export type Span = { block: number; start: number; end: number };

export type Occurrence = { text: string; pages: number[]; spans: Span[]; rects: Rect[] };

export type Verification = { verified: boolean; reason: string | null; occurrences: Occurrence[] };

export type Citation = {
  type: "citation";
  document_id: string;
  filename: string;
  occurrences: Occurrence[];
};

export type Segment =
  | { type: "text"; text: string }
  | Citation
  | { type: "rejected"; filename: string | null }
  | ToolStep
  | { type: "notice"; text: string };

export type ToolStep = { type: "tool"; round: number; action: string; outcome: string; ok: boolean };

export type Coverage = {
  document_id: string;
  filename: string;
  passages_read: number;
  passages_total: number;
  pages_read: number[];
  complete: boolean;
};

export type Message = {
  id: string;
  role: "user" | "assistant";
  status: "streaming" | "complete" | "cancelled" | "error";
  segments: Segment[];
  coverage: Coverage[];
  error: string | null;
};

export type Conversation = { id: string; title: string; document_ids: string[]; created_at: string };

export type ClauseSide = {
  number: string;
  title: string;
  parts: { text: string; changed: boolean }[];
  location: Occurrence;
};

export type Change = {
  type: "added" | "removed" | "changed";
  significance: "high" | "medium" | "low";
  reasons: string[];
  old: ClauseSide | null;
  new: ClauseSide | null;
};

export type Comparison = { unchanged: number; summary?: string[]; warnings: string[]; changes: Change[] };
