"""REAL Tesseract OCR on a scanned (image-only) invoice rendered from one of the synthetic invoices."""
import io

import pytest

from core.ingest import parsers as P

pytestmark = pytest.mark.integration


def test_scanned_invoice_pdf_is_read_by_ocr(syn_dir):
    from PIL import Image
    import pdfplumber
    src = next((syn_dir / "invoices").glob("*.pdf")).read_bytes()
    truth = P.parse_invoice_pdf(src)
    with pdfplumber.open(io.BytesIO(src)) as pdf:
        img = pdf.pages[0].to_image(resolution=250).original.convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="PDF")  # image-only PDF: no text layer
    got = P.parse_invoice_pdf(buf.getvalue())   # raises OCRUnavailable with install instructions if Tesseract is missing
    assert got.extraction["method"] == "ocr" and got.invoice_number == truth.invoice_number and got.total == truth.total
