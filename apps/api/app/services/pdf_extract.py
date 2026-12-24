"""PDF text extraction with per-character horizontal positions.

Each block is one visual line. Coordinates are fractions of the displayed page
(0..1, origin top-left), so the viewer can draw highlights at any zoom level.
"""

import io
import re
from collections import Counter
from collections.abc import Callable

import pdfplumber
from pdfminer.layout import LTChar
from pdfminer.pdfdocument import PDFEncryptionError, PDFPasswordIncorrect
from pdfminer.pdftypes import resolve1

from .extraction import ExtractionError, ExtractedBlock, ExtractedDocument, PageInfo

MIN_PAGE_CHARS = 20  # fewer readable characters than this = treat as image-only
EDGE_BAND = 0.09  # top/bottom strip where headers and footers live
_PAGE_NUMBER = re.compile(r"^(page\s*)?#(\s*(of|/)\s*#)?$|^-\s*#\s*-$", re.IGNORECASE)


def _is_password_error(error: BaseException) -> bool:
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, (PDFPasswordIncorrect, PDFEncryptionError)):
            return True
        if any(isinstance(a, (PDFPasswordIncorrect, PDFEncryptionError)) for a in seen.args):
            return True
        seen = seen.__cause__ or seen.__context__
    return False


def _visible_area(page) -> tuple[float, float, float, float]:
    """(left, top, width, height) of what a viewer shows, in character space.

    Computed from the raw page boxes: pdfplumber's own cropbox is wrong on
    rotated pages.
    """

    def box(values) -> tuple[float, float, float, float]:
        x0, y0, x1, y1 = (float(resolve1(v)) for v in resolve1(values))
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)

    media = box(page.page_obj.mediabox)
    crop = box(page.page_obj.cropbox or page.page_obj.mediabox)
    # margins hidden by the crop, in the order left, top, right, bottom
    margins = [
        max(crop[0] - media[0], 0),
        max(media[3] - crop[3], 0),
        max(media[2] - crop[2], 0),
        max(crop[1] - media[1], 0),
    ]
    turns = (page.page_obj.rotate // 90) % 4  # clockwise quarter turns
    margins = margins[-turns:] + margins[:-turns] if turns else margins
    left, top, right, bottom = margins
    x0, page_top, x1, page_bottom = page.bbox
    return x0 + left, page_top + top, x1 - x0 - left - right, page_bottom - page_top - top - bottom


def _keep_only_needed_attributes(page) -> None:
    """Make pdfplumber record just the character fields used here.

    By default it resolves some twenty attributes per character, which was most
    of the extraction time and matters on a small server. Mirrors the coordinate
    handling of pdfplumber's Page.process_object.
    """
    original = page.process_object
    media_x0, media_top = page.mediabox[:2]

    def process(obj):
        if not isinstance(obj, LTChar):
            return original(obj)
        top = page.height - obj.y1 + media_top
        return {
            "object_type": "char",
            "page_number": page.page_number,
            "text": obj.get_text(),
            "x0": obj.x0 + media_x0,
            "x1": obj.x1 + media_x0,
            "y0": obj.y0,
            "y1": obj.y1,
            "top": top,
            "bottom": page.height - obj.y0 + media_top,
            "doctop": page.initial_doctop + top,
            "upright": obj.upright,
            "size": obj.size,
            "width": obj.width,
            "height": obj.height,
            "matrix": obj.matrix,
        }

    page.process_object = process


def _page_lines(page, page_number: int) -> list[ExtractedBlock]:
    left, top, width, height = _visible_area(page)
    lines: list[list[tuple[str, dict | None]]] = [[]]
    for char, source in page.get_textmap(x_tolerance=2, y_tolerance=3).tuples:
        if char == "\n":
            lines.append([])
        else:
            lines[-1].append((char, source))

    def frac(value: float, origin: float, size: float) -> float:
        return round(min(max((value - origin) / size, 0.0), 1.0), 4)

    blocks = []
    for line in lines:
        text = "".join(c for c, _ in line)
        boxes = [source for _, source in line if source is not None]
        if not text.strip() or not boxes:
            continue
        xs = [
            [frac(s["x0"], left, width), frac(s["x1"], left, width)] if s else None
            for _, s in line
        ]
        blocks.append(
            ExtractedBlock(
                text=text,
                kind="line",
                page_number=page_number,
                data={
                    "top": frac(min(s["top"] for s in boxes), top, height),
                    "bottom": frac(max(s["bottom"] for s in boxes), top, height),
                    "xs": xs,
                },
            )
        )
    return blocks


def mark_furniture(blocks: list[ExtractedBlock], page_count: int) -> None:
    """Flag running headers, footers and page numbers.

    They stay visible but are left out of the search text, so that a sentence
    running over a page break is still one continuous string.
    """

    def key(block: ExtractedBlock) -> str:
        return re.sub(r"\d+", "#", " ".join(block.text.split())).lower()

    def in_edge(block: ExtractedBlock) -> bool:
        return block.data["bottom"] <= EDGE_BAND or block.data["top"] >= 1 - EDGE_BAND

    edge = [b for b in blocks if in_edge(b)]
    pages_with = Counter()
    for k, _page in {(key(b), b.page_number) for b in edge}:
        pages_with[k] += 1
    needed = max(3, page_count // 2)
    for block in edge:
        k = key(block)
        if _PAGE_NUMBER.match(k) or pages_with[k] >= needed:
            block.data["furniture"] = True


def extract_pdf(
    data: bytes,
    max_pages: int,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
) -> ExtractedDocument:
    try:
        pdf = pdfplumber.open(io.BytesIO(data))
        total = len(pdf.pages)
    except Exception as error:
        if _is_password_error(error):
            raise ExtractionError("This PDF is password protected. Remove the password and upload it again.")
        raise ExtractionError("This PDF is damaged and could not be opened.")

    with pdf:
        if total == 0:
            raise ExtractionError("This PDF has no pages.")
        if total > max_pages:
            raise ExtractionError(f"This PDF has {total} pages; the limit is {max_pages}.")
        blocks: list[ExtractedBlock] = []
        pages: list[PageInfo] = []
        for number, page in enumerate(pdf.pages, start=1):
            try:
                _keep_only_needed_attributes(page)
                lines = _page_lines(page, number)
                has_images = bool(page.images)
            except Exception:
                lines, has_images = [], True  # reported as unreadable below
            readable = sum(len(b.text.strip()) for b in lines)
            # A page with a little text and no images is simply short, not scanned.
            unreadable = readable == 0 or (readable < MIN_PAGE_CHARS and has_images)
            pages.append(PageInfo(number=number, readable=not unreadable))
            blocks.extend(lines)
            page.close()  # release the page's cached objects (long documents)
            on_progress(number, total)

    unreadable_pages = [p.number for p in pages if not p.readable]
    if len(unreadable_pages) == len(pages):
        raise ExtractionError(
            "No readable text was found. This looks like a scanned or image-only PDF, "
            "which is not supported (no OCR)."
        )
    mark_furniture(blocks, total)
    return ExtractedDocument(blocks=blocks, page_count=total, unreadable_pages=unreadable_pages)
