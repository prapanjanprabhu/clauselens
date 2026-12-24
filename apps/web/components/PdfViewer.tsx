"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";
import type { Rect } from "@/lib/types";

pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

type Props = { data: ArrayBuffer; highlights: Rect[] };

/** A page is only rendered while it is near the viewport, so long files stay light. */
function LazyPage({ number, width, highlights }: { number: number; width: number; highlights: Rect[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);
  const [ratio, setRatio] = useState(1.414);

  useEffect(() => {
    const observer = new IntersectionObserver(([entry]) => setVisible(entry.isIntersecting), {
      rootMargin: "800px 0px",
    });
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={ref}
      data-page={number}
      className="relative mx-auto mb-4 bg-white shadow"
      style={{ width, height: width * ratio }}
    >
      {visible && (
        <Page
          pageNumber={number}
          width={width}
          renderTextLayer={false}
          renderAnnotationLayer={false}
          onLoadSuccess={(page) => {
            const viewport = page.getViewport({ scale: 1 });
            setRatio(viewport.height / viewport.width);
          }}
        />
      )}
      {highlights.map((r, i) => (
        <mark
          key={i}
          data-highlight
          className="pointer-events-none absolute bg-yellow-300/50 mix-blend-multiply"
          style={{
            left: `${r.x0 * 100}%`,
            width: `${(r.x1 - r.x0) * 100}%`,
            top: `${r.top * 100}%`,
            height: `${(r.bottom - r.top) * 100}%`,
          }}
        />
      ))}
    </div>
  );
}

export default function PdfViewer({ data, highlights }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [pages, setPages] = useState(0);
  const [width, setWidth] = useState(600);
  const [zoom, setZoom] = useState(1);
  // PDF.js takes ownership of the buffer it is given, so hand it a copy.
  const file = useMemo(() => ({ data: new Uint8Array(data.slice(0)) }), [data]);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(Math.min(entry.contentRect.width - 32, 900)));
    observer.observe(container.current!);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const first = highlights[0];
    if (!first || !pages) return;
    const scroller = container.current!;
    const page = scroller.querySelector<HTMLElement>(`[data-page="${first.page}"]`);
    if (page) {
      scroller.scrollTo({ top: page.offsetTop + first.top * page.offsetHeight - scroller.clientHeight / 3 });
    }
  }, [highlights, pages, width, zoom]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="flex items-center justify-end gap-2 border-b border-line px-3 py-1 text-xs">
        <span className="mr-auto text-muted">{pages ? `${pages} ${pages === 1 ? "page" : "pages"}` : ""}</span>
        <button type="button" className="rounded border border-line px-2" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))} aria-label="Zoom out">
          −
        </button>
        <span className="w-10 text-center">{Math.round(zoom * 100)}%</span>
        <button type="button" className="rounded border border-line px-2" onClick={() => setZoom((z) => Math.min(2.5, z + 0.25))} aria-label="Zoom in">
          +
        </button>
      </div>
      <div ref={container} className="relative min-h-0 flex-1 overflow-auto bg-subtle p-4">
        <Document
          // react-pdf 11 suspends by default; the retry remounts and reloads forever here.
          suspense={false}
          file={file}
          onLoadSuccess={(pdf) => setPages(pdf.numPages)}
          loading={<p className="text-sm text-muted">Rendering PDF…</p>}
          error={<p className="text-sm text-danger">This PDF could not be displayed.</p>}
        >
          {Array.from({ length: pages }, (_, i) => (
            <LazyPage
              key={i}
              number={i + 1}
              width={Math.round(width * zoom)}
              highlights={highlights.filter((r) => r.page === i + 1)}
            />
          ))}
        </Document>
      </div>
    </div>
  );
}
