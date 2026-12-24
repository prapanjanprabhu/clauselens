"""Renders the page with PDFium and checks each rectangle covers the ink.

This catches coordinate mistakes (flipped axis, rotation, crop box) that text
assertions cannot see.
"""

import io

import pypdfium2
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import RectangleObject
from reportlab.pdfgen import canvas

from app.services.pdf_extract import extract_pdf

TEXT = "AED 100,000 liability cap applies"


def make_page(rotation: int, crop: bool) -> bytes:
    """A 400x600 page, stored rotated, that reads upright in a viewer."""
    width, height = 400, 600  # as displayed
    raw_width, raw_height = (height, width) if rotation in (90, 270) else (width, height)
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=(raw_width, raw_height))
    # Counter-rotate the content so that /Rotate brings it back upright.
    if rotation == 90:
        c.translate(raw_width, 0)
    elif rotation == 180:
        c.translate(raw_width, raw_height)
    elif rotation == 270:
        c.translate(0, raw_height)
    c.rotate(rotation)
    c.setFont("Helvetica", 16)
    c.drawString(60, 450, TEXT)
    c.showPage()
    c.save()

    writer = PdfWriter()
    page = writer.add_page(PdfReader(io.BytesIO(out.getvalue())).pages[0])
    if rotation:
        page.rotate(rotation)
    if crop:  # an asymmetric crop, so that swapped edges are noticed
        page.cropbox = RectangleObject((20, 30, raw_width - 10, raw_height - 5))
    result = io.BytesIO()
    writer.write(result)
    return result.getvalue()


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
@pytest.mark.parametrize("crop", [False, True])
def test_line_rectangle_covers_the_rendered_ink(rotation, crop):
    assert_rectangle_covers_ink(make_page(rotation, crop))


def assert_rectangle_covers_ink(data: bytes):
    [block] = extract_pdf(data, max_pages=5).blocks
    assert block.text == TEXT

    image = pypdfium2.PdfDocument(data)[0].render(scale=2).to_pil().convert("L")
    left, top, right, bottom = image.point(lambda v: 255 if v < 128 else 0).getbbox()
    x0 = min(b[0] for b in block.data["xs"] if b) * image.width
    x1 = max(b[1] for b in block.data["xs"] if b) * image.width
    y0 = block.data["top"] * image.height
    y1 = block.data["bottom"] * image.height

    slack = 6  # pixels: glyph side bearings and antialiasing
    assert x0 - slack <= left and right <= x1 + slack
    assert y0 - slack <= top and bottom <= y1 + slack
    assert abs(x0 - left) < 10 and abs(x1 - right) < 10


@pytest.mark.parametrize("rotation", [0, 90, 180, 270])
def test_page_whose_origin_is_not_zero(rotation):
    reader = PdfReader(io.BytesIO(make_page(rotation, crop=False)))
    writer = PdfWriter()
    page = writer.add_page(reader.pages[0])
    box = page.mediabox
    shifted = RectangleObject((box.left - 40, box.bottom - 25, box.right + 15, box.top + 10))
    page.mediabox = shifted
    page.cropbox = shifted
    out = io.BytesIO()
    writer.write(out)
    assert_rectangle_covers_ink(out.getvalue())
