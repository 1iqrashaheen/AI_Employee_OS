"""Text extraction: TXT, DOCX, PDF (text layer, with OCR for scanned pages) and images (OCR)."""
import io
from dataclasses import dataclass, field
from typing import Optional

from .config import Settings, get_settings
from .errors import DocIntError

LOW_TEXT_CHARS = 25          # a PDF page with fewer characters than this is treated as scanned
LOW_OCR_CONFIDENCE = 60.0
MAX_IMAGE_PIXELS = 40_000_000

_ocr_state: dict = {}


@dataclass
class PageText:
    page: Optional[int]
    text: str
    method: str                      # "text", "ocr", "docx", "txt"


@dataclass
class Extraction:
    pages: list
    method: str
    warnings: list = field(default_factory=list)
    ocr_confidence: Optional[float] = None
    page_count: int = 0


def _tesseract():
    """pytesseract, pointed at TESSERACT_CMD when set (on Windows, e.g. C:\\Program Files\\Tesseract-OCR\\tesseract.exe)."""
    import os
    import pytesseract
    if os.getenv("TESSERACT_CMD"):
        pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]
    return pytesseract


def ocr_available() -> bool:
    if "ok" not in _ocr_state:
        try:
            _tesseract().get_tesseract_version()
            _ocr_state["ok"] = True
        except Exception:
            _ocr_state["ok"] = False
    return _ocr_state["ok"]


def ocr_image(img, lang: str) -> tuple[str, float]:
    """Returns (text, mean word confidence 0-100). Grayscale + upscale + contrast first, as small scans OCR badly."""
    pytesseract = _tesseract()
    from PIL import ImageOps
    img = img.convert("L")
    if img.width < 1000:
        img = img.resize((img.width * 2, img.height * 2))
    img = ImageOps.autocontrast(img)
    data = pytesseract.image_to_data(img, lang=lang, output_type=pytesseract.Output.DICT)
    confs = []
    for txt, conf in zip(data["text"], data["conf"]):
        if txt.strip():
            try:
                if float(conf) >= 0:
                    confs.append(float(conf))
            except ValueError:
                pass
    text = pytesseract.image_to_string(img, lang=lang)
    return text, (sum(confs) / len(confs) if confs else 0.0)


def _txt(data: bytes) -> Extraction:
    warnings = []
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
        warnings.append("The file is not UTF-8; it was decoded as Windows-1252, so some characters may be wrong.")
    return Extraction([PageText(None, text, "txt")], "txt", warnings, page_count=1)


def _docx(data: bytes) -> Extraction:
    try:
        from docx import Document
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        doc = Document(io.BytesIO(data))
    except Exception:
        raise DocIntError(422, "FILE_CORRUPT", "The Word document could not be opened.")
    blocks = []
    for child in doc.element.body.iterchildren():
        if child.tag.endswith("}p"):
            t = Paragraph(child, doc).text.strip()
            if t:
                blocks.append(t)
        elif child.tag.endswith("}tbl"):
            for row in Table(child, doc).rows:
                cells = []
                for c in row.cells:
                    if c.text.strip() and c.text.strip() not in cells:
                        cells.append(c.text.strip())
                if cells:
                    blocks.append(" | ".join(cells))
    return Extraction([PageText(None, "\n\n".join(blocks), "docx")], "docx",
                      ["Headers, footers and text boxes are not extracted."], page_count=1)


def _pdf_page_text(page) -> str:
    """Text of one page as paragraphs: the PDF engine groups lines into blocks; lines inside a block are joined."""
    paras = []
    for b in page.get_text("blocks", sort=True):
        if b[6] != 0:                                    # skip image blocks
            continue
        lines = [l.strip() for l in b[4].splitlines() if l.strip()]
        text = ""
        for l in lines:
            text = text[:-1] + l if text.endswith("-") and l[:1].islower() else (f"{text} {l}" if text else l)
        if text:
            paras.append(text)
    return "\n\n".join(paras)


def _pdf(data: bytes, s: Settings) -> Extraction:
    try:
        import pymupdf
    except ImportError:                                  # older PyMuPDF versions
        import fitz as pymupdf
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        raise DocIntError(422, "FILE_CORRUPT", "The PDF could not be opened.")
    if doc.needs_pass:
        raise DocIntError(422, "PDF_PASSWORD_PROTECTED", "The PDF is password protected.")
    if doc.page_count > s.max_pages:
        raise DocIntError(413, "TOO_MANY_PAGES", f"The PDF has {doc.page_count} pages; the limit is {s.max_pages}.")
    can_ocr = s.ocr_enabled and ocr_available()
    pages, warnings, confs, ocr_pages = [], [], [], 0
    for i, page in enumerate(doc, start=1):
        raw = page.get_text("text") or ""
        if len(raw.strip()) >= LOW_TEXT_CHARS:
            pages.append(PageText(i, _pdf_page_text(page), "text"))
            continue
        if not can_ocr:
            warnings.append(f"Page {i} has no text layer and OCR is not available, so it was skipped.")
            pages.append(PageText(i, "", "text"))
            continue
        from PIL import Image
        pix = page.get_pixmap(matrix=pymupdf.Matrix(200 / 72, 200 / 72))
        t, conf = ocr_image(Image.open(io.BytesIO(pix.tobytes("png"))), s.ocr_lang)
        pages.append(PageText(i, t, "ocr"))
        confs.append(conf)
        ocr_pages += 1
    if not any(p.text.strip() for p in pages):
        raise DocIntError(422, "NO_TEXT_FOUND", "No text could be extracted. " + (
            "The PDF looks scanned and OCR is not available." if not can_ocr else "The pages appear to be blank."))
    method = "pdf-text" if not ocr_pages else ("pdf-ocr" if ocr_pages == len(pages) else "pdf-text+ocr")
    conf = round(sum(confs) / len(confs), 1) if confs else None
    if conf is not None and conf < LOW_OCR_CONFIDENCE:
        warnings.append(f"OCR confidence is low ({conf}%). The extracted text may contain mistakes.")
    return Extraction(pages, method, warnings, conf, len(pages))


def _image(data: bytes, s: Settings) -> Extraction:
    if not (s.ocr_enabled and ocr_available()):
        raise DocIntError(422, "OCR_UNAVAILABLE", "Reading text from images needs OCR (Tesseract), which is not available.")
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        raise DocIntError(422, "FILE_CORRUPT", "The image could not be opened.")
    text, conf = ocr_image(img, s.ocr_lang)
    if not text.strip():
        raise DocIntError(422, "NO_TEXT_FOUND", "No text was found in the image.")
    warnings = [f"OCR confidence is low ({conf:.0f}%). The extracted text may contain mistakes."] if conf < LOW_OCR_CONFIDENCE else []
    return Extraction([PageText(1, text, "ocr")], "image-ocr", warnings, round(conf, 1), 1)


def extract(data: bytes, file_type: str) -> Extraction:
    s = get_settings()
    if file_type == "txt":
        ex = _txt(data)
    elif file_type == "docx":
        ex = _docx(data)
    elif file_type == "pdf":
        ex = _pdf(data, s)
    elif file_type in ("png", "jpeg"):
        ex = _image(data, s)
    else:
        raise DocIntError(415, "UNSUPPORTED_FILE_TYPE", "Unsupported file type.")
    if not any(p.text.strip() for p in ex.pages):
        raise DocIntError(422, "NO_TEXT_FOUND", "The document contains no readable text.")
    return ex
