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
