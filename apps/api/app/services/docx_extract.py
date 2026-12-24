"""DOCX extraction: paragraphs and table cells in reading order.

Walks the XML directly so that content controls, tracked insertions, nested
tables and Word's automatic clause numbering are not silently lost.
"""

import io
from collections.abc import Callable

import docx
from docx.oxml.ns import qn

from .extraction import ExtractionError, ExtractedBlock, ExtractedDocument

_SKIP = {qn("w:del"), qn("w:moveFrom"), qn("w:txbxContent"), qn("w:pPr"), qn("w:rPr")}
_WRAPPERS = {qn("w:sdt"), qn("w:sdtContent"), qn("w:customXml"), qn("w:ins")}
_ROMAN = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
          (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")]


def _text(element) -> str:
    parts: list[str] = []
    for child in element:
        if child.tag in _SKIP:
            continue
        if child.tag == qn("w:t"):
            parts.append(child.text or "")
        elif child.tag == qn("w:tab"):
            parts.append("\t")
        elif child.tag in (qn("w:br"), qn("w:cr")):
            parts.append("\n")
        elif child.tag == qn("w:noBreakHyphen"):
            parts.append("-")
        else:
            parts.append(_text(child))
    return "".join(parts)


def _children(element):
    """Paragraphs and tables of a container, looking through wrapper elements."""
    for child in element:
        if child.tag in (qn("w:p"), qn("w:tbl"), qn("w:tr"), qn("w:tc")):
            yield child
        elif child.tag in _WRAPPERS:
            yield from _children(child)


def _val(element, *path: str) -> str | None:
    for name in path:
        if element is None:
            return None
        element = element.find(qn(name))
    return None if element is None else element.get(qn("w:val"))


def _format_number(value: int, style: str) -> str:
    if style in ("lowerLetter", "upperLetter"):
        letters = chr(ord("a") + (value - 1) % 26) * ((value - 1) // 26 + 1)
        return letters.upper() if style == "upperLetter" else letters
    if style in ("lowerRoman", "upperRoman"):
        out = ""
        for size, symbol in _ROMAN:
            count, value = divmod(value, size)
            out += symbol * count
        return out.upper() if style == "upperRoman" else out
    return str(value)


class _Numbering:
    """Recreates the labels Word generates for numbered lists ("2.1", "(a)")."""

    def __init__(self, document):
        self.levels: dict[str, dict[int, tuple[str, str, int]]] = {}
        self.counters: dict[str, dict[int, int]] = {}
        try:
            root = document.part.numbering_part.element
        except (KeyError, NotImplementedError, AttributeError):
            root = None
        self.style_num = {}
        for style in document.styles.element.findall(qn("w:style")):
            num_id = _val(style, "w:pPr", "w:numPr", "w:numId")
            if num_id:
                level = int(_val(style, "w:pPr", "w:numPr", "w:ilvl") or 0)
                self.style_num[style.get(qn("w:styleId"))] = (num_id, level)
        if root is None:
            return
        abstract = {}
        for item in root.findall(qn("w:abstractNum")):
            abstract[item.get(qn("w:abstractNumId"))] = {
                int(level.get(qn("w:ilvl"))): (
                    _val(level, "w:numFmt") or "decimal",
                    _val(level, "w:lvlText") or "",
                    int(_val(level, "w:start") or 1),
                )
                for level in item.findall(qn("w:lvl"))
            }
        for num in root.findall(qn("w:num")):
            self.levels[num.get(qn("w:numId"))] = abstract.get(_val(num, "w:abstractNumId"), {})

    def label(self, paragraph) -> str:
        num_id = _val(paragraph, "w:pPr", "w:numPr", "w:numId")
        level = int(_val(paragraph, "w:pPr", "w:numPr", "w:ilvl") or 0)
        if num_id is None:
            styled = self.style_num.get(_val(paragraph, "w:pPr", "w:pStyle"))
            if not styled:
                return ""
            num_id, level = styled
        levels = self.levels.get(num_id, {})
        if level not in levels:
            return ""
        counters = self.counters.setdefault(num_id, {})
        counters[level] = counters.get(level, levels[level][2] - 1) + 1
        for deeper in [k for k in counters if k > level]:
            del counters[deeper]
        style, template, _ = levels[level]
        if style in ("bullet", "none"):
            return ""
        for index, (other_style, _text_, start) in levels.items():
            value = counters.get(index, start)
            template = template.replace(f"%{index + 1}", _format_number(value, other_style))
        return template


def extract_docx(
    data: bytes,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
) -> ExtractedDocument:
    try:
        document = docx.Document(io.BytesIO(data))
        body = document.element.body
        numbering = _Numbering(document)
        heading_styles = {
            s.get(qn("w:styleId")): (_val(s, "w:name") or "")
            for s in document.styles.element.findall(qn("w:style"))
        }
    except Exception:
        raise ExtractionError("This Word file is damaged and could not be opened.")

    blocks: list[ExtractedBlock] = []
    tables = 0

    def paragraph(element, cell: dict | None) -> None:
        text = _text(element)
        if not text.strip():
            return
        label = numbering.label(element)
        if label:
            text = f"{label} {text}"
        style = heading_styles.get(_val(element, "w:pPr", "w:pStyle"), "").lower()
        data_ = {}
        if style.startswith("heading") or style == "title":
            data_["heading"] = int(style.split()[-1]) if style.split()[-1].isdigit() else 1
        if cell:
            data_["cell"] = cell
        blocks.append(ExtractedBlock(text=text, kind="paragraph", data=data_))

    def walk(container, cell: dict | None) -> None:
        nonlocal tables
        for child in _children(container):
            if child.tag == qn("w:p"):
                paragraph(child, cell)
            elif child.tag == qn("w:tbl"):
                table_id = tables
                tables += 1
                rows = [c for c in _children(child) if c.tag == qn("w:tr")]
                for row_index, row in enumerate(rows):
                    cells = [c for c in _children(row) if c.tag == qn("w:tc")]
                    # grid column, counting merged cells and skipped leading columns
                    column = int(_val(row, "w:trPr", "w:gridBefore") or 0)
                    for tc in cells:
                        span = int(_val(tc, "w:tcPr", "w:gridSpan") or 1)
                        walk(tc, {"table": table_id, "row": row_index, "col": column, "span": span})
                        column += span

    top_level = list(_children(body))
    for number, child in enumerate(top_level, start=1):
        walk([child], None)
        if number % 50 == 0 or number == len(top_level):
            on_progress(number, len(top_level))

    if not blocks:
        raise ExtractionError("This Word file contains no readable text.")
    return ExtractedDocument(blocks=blocks)
