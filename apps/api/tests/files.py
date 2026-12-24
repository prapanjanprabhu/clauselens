"""Builds synthetic contracts in memory for the tests."""

import io

import docx
from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

WIDTH, HEIGHT = A4


def pdf(pages: list[list[str]], header: str | None = None, numbered: bool = False) -> bytes:
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=A4)
    for number, lines in enumerate(pages, start=1):
        c.setFont("Helvetica", 11)
        if header:
            c.drawString(72, HEIGHT - 40, header)
        for i, line in enumerate(lines):
            c.drawString(72, HEIGHT - 100 - 16 * i, line)
        if numbered:
            c.drawString(WIDTH / 2, 30, f"Page {number} of {len(pages)}")
        c.showPage()
    c.save()
    return out.getvalue()


def image_only_pdf(text_pages: list[list[str]] | None = None) -> bytes:
    """A page holding only a picture, optionally after some normal pages."""
    from PIL import Image
    from reportlab.lib.utils import ImageReader

    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=A4)
    for lines in text_pages or []:
        for i, line in enumerate(lines):
            c.drawString(72, HEIGHT - 100 - 16 * i, line)
        c.showPage()
    c.drawImage(ImageReader(Image.new("RGB", (200, 200), "gray")), 72, 400, 400, 400)
    c.showPage()
    c.save()
    return out.getvalue()


def rotated(data: bytes, degrees: int) -> bytes:
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(data)).pages:
        writer.add_page(page).rotate(degrees)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def encrypted(data: bytes) -> bytes:
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(data)).pages:
        writer.add_page(page)
    writer.encrypt("secret")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def word() -> bytes:
    document = docx.Document()
    document.add_heading("Services Agreement", level=1)
    document.add_paragraph("Term", style="List Number")
    document.add_paragraph("Termination", style="List Number")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Liability cap"
    table.cell(0, 1).text = "AED 100,000"
    table.cell(1, 0).merge(table.cell(1, 1)).text = "Merged cell appears once"
    document.add_paragraph("Either party may terminate on thirty (30) days\u2019 written notice.")
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()
