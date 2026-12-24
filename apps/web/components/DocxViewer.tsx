"use client";

import { useEffect, useRef, type ReactNode } from "react";
import type { Block, Span } from "@/lib/types";

type Props = { blocks: Block[]; highlights: Span[] };

/** React escapes the text, so document content can never inject markup. */
function Paragraph({ block, span }: { block: Block; span?: Span }) {
  let content: ReactNode = block.text;
  if (span) {
    const chars = Array.from(block.text); // offsets are code points
    content = (
      <>
        {chars.slice(0, span.start).join("")}
        <mark data-highlight className="bg-yellow-300/60 text-inherit">
          {chars.slice(span.start, span.end).join("")}
        </mark>
        {chars.slice(span.end).join("")}
      </>
    );
  }
  const style = block.heading ? "mt-4 text-lg font-semibold" : "";
  return <p className={`mb-2 whitespace-pre-wrap ${style}`}>{content}</p>;
}

export default function DocxViewer({ blocks, highlights }: Props) {
  const container = useRef<HTMLDivElement>(null);

  useEffect(() => {
    container.current?.querySelector("[data-highlight]")?.scrollIntoView({ block: "center" });
  }, [highlights]);

  const paragraph = (b: Block) => (
    <Paragraph key={b.ordinal} block={b} span={highlights.find((s) => s.block === b.ordinal)} />
  );

  // Group consecutive cell paragraphs back into their tables.
  const sections: ReactNode[] = [];
  for (let i = 0; i < blocks.length; ) {
    const table = blocks[i].cell?.table;
    if (table === undefined) {
      sections.push(paragraph(blocks[i++]));
      continue;
    }
    const rows = new Map<number, Map<number, Block[]>>();
    while (i < blocks.length && blocks[i].cell?.table === table) {
      const { row, col } = blocks[i].cell!;
      const cells = rows.get(row) ?? new Map<number, Block[]>();
      cells.set(col, [...(cells.get(col) ?? []), blocks[i++]]);
      rows.set(row, cells);
    }
    sections.push(
      <table key={`table-${table}-${i}`} className="mb-3 w-full border-collapse">
        <tbody>
          {[...rows].map(([row, cells]) => {
            const tds: ReactNode[] = [];
            let next = 0; // empty cells have no blocks, so pad to keep columns aligned
            for (const [col, content] of cells) {
              for (; next < col; next++) tds.push(<td key={next} className="border border-line" />);
              const span = content[0].cell!.span;
              tds.push(
                <td key={col} colSpan={span} className="border border-line p-2 align-top">
                  {content.map(paragraph)}
                </td>,
              );
              next = col + span;
            }
            return <tr key={row}>{tds}</tr>;
          })}
        </tbody>
      </table>,
    );
  }

  return (
    <div ref={container} className="h-full overflow-auto bg-subtle p-4">
      <article className="mx-auto max-w-3xl bg-panel p-8 text-sm leading-relaxed shadow">{sections}</article>
    </div>
  );
}
