import io
import zipfile

import pytest

from docint.chunking import chunk_pages
from docint.cleaning import clean_text
from docint.config import get_settings
from docint.errors import DocIntError
from docint.extract import extract, ocr_available
from docint.llm import GeminiLLM, get_llm
from docint.repo import MemoryRepo
from docint.safety import detect_type, sanitize_filename, validate_upload
from docint.search import BM25Index, is_relevant, stem, tokens
from docint.service import DocumentService
from docint.storage import FileStore

from .conftest import FakeLLM, sample

needs_ocr = pytest.mark.skipif(not ocr_available(), reason="Tesseract is not installed")


def err_code(fn, *a, **k):
    with pytest.raises(DocIntError) as e:
        fn(*a, **k)
    return e.value.code


# ---------------- upload safety ----------------
def test_filename_sanitized():
    assert sanitize_filename("../../etc/passwd.txt") == "passwd.txt"
    assert sanitize_filename("C:\\Users\\me\\a.pdf") == "a.pdf"
    assert sanitize_filename(None) == "document" and sanitize_filename("a\x00b.txt") == "ab.txt"


def test_validation_rules(monkeypatch):
    assert err_code(validate_upload, "a.exe", b"MZ...") == "UNSUPPORTED_FILE_TYPE"
    assert err_code(validate_upload, "a.txt", b"") == "EMPTY_FILE"
    assert err_code(validate_upload, "a.txt", sample("quarterly_report.pdf")) == "FILE_TYPE_MISMATCH"   # a PDF renamed to .txt
    assert err_code(validate_upload, "a.pdf", b"\x00\x01\x02binary") == "FILE_CORRUPT"
    monkeypatch.setenv("DOC_MAX_UPLOAD_MB", "1")
    assert err_code(validate_upload, "a.txt", b"x" * (1024 * 1024 + 1)) == "FILE_TOO_LARGE"
    assert validate_upload("Report.PDF", sample("quarterly_report.pdf")).file_type == "pdf"


def test_zip_without_word_document_is_not_docx():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("hello.txt", "hi")
    assert detect_type(buf.getvalue()) is None
    assert err_code(validate_upload, "a.docx", buf.getvalue()) == "FILE_CORRUPT"


# ---------------- extraction ----------------
def test_docx_paragraphs_and_table():
    t = extract(sample("employee_handbook.docx"), "docx").pages[0].text
    assert "24 days of paid annual leave" in t and "Hotel | $150 per night" in t


def test_pdf_pages_keep_numbers():
    ex = extract(sample("quarterly_report.pdf"), "pdf")
    assert ex.method == "pdf-text" and ex.page_count == 3
    assert "$4.2 million" in ex.pages[0].text and "Lahore" in ex.pages[2].text and ex.pages[1].page == 2


def test_txt_encoding_fallback_warns():
    ex = extract("Café résumé naïve".encode("cp1252"), "txt")
    assert "Café" in ex.pages[0].text and ex.warnings


@needs_ocr
def test_ocr_image_and_scanned_pdf():
    inv = extract(sample("invoice_scan.png"), "png")
    assert "INV-2041" in inv.pages[0].text and "1,275.00" in inv.pages[0].text and inv.ocr_confidence > 80
    scan = extract(sample("scanned_contract.pdf"), "pdf")
    assert scan.method == "pdf-ocr" and "$3,000" in scan.pages[0].text


def test_ocr_disabled_gives_clear_errors(monkeypatch):
    monkeypatch.setenv("DOC_OCR_ENABLED", "false")
    assert err_code(extract, sample("invoice_scan.png"), "png") == "OCR_UNAVAILABLE"
    assert err_code(extract, sample("scanned_contract.pdf"), "pdf") == "NO_TEXT_FOUND"


def test_pdf_limits_and_password(monkeypatch):
    import pymupdf
    monkeypatch.setenv("DOC_MAX_PAGES", "2")
    assert err_code(extract, sample("quarterly_report.pdf"), "pdf") == "TOO_MANY_PAGES"
    monkeypatch.delenv("DOC_MAX_PAGES")
    doc = pymupdf.open(stream=sample("quarterly_report.pdf"), filetype="pdf")
    locked = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="secret")
    assert err_code(extract, locked, "pdf") == "PDF_PASSWORD_PROTECTED"
    assert err_code(extract, b"%PDF-1.4 not really a pdf", "pdf") == "FILE_CORRUPT"


# ---------------- cleaning and chunking ----------------
def test_clean_text():
    assert clean_text("ad-\nvance notice\u00ad\x00 ok", reflow=True) == "advance notice ok"
    assert clean_text("a\r\n\r\n\r\n\r\nb   c") == "a\n\nb c"
    assert clean_text("one wrapped\nline", reflow=True) == "one wrapped line"


def test_chunks_cover_text_with_pages_and_overlap():
    sents = [f"Sentence {i} explains topic {i % 9} with some extra words." for i in range(150)]
    page1, page2 = " ".join(sents[:80]), " ".join(sents[80:])
    cs = chunk_pages([(1, page1), (2, page2)], 1000, 0.12)
    assert {c.page for c in cs} == {1, 2} and [c.index for c in cs] == list(range(len(cs)))
    assert all(0 < len(c.text) <= 1250 for c in cs)
    joined = " ".join(c.text for c in cs)
    assert all(f"Sentence {i} " in joined for i in range(150))                # nothing lost
    first_page = [c for c in cs if c.page == 1]
    assert any(a.text[-30:].split()[-3:] and " ".join(a.text.split()[-3:]) in b.text
               for a, b in zip(first_page, first_page[1:]))                   # consecutive chunks overlap


def test_chunk_edge_cases():
    assert chunk_pages([(None, "")]) == []
    one = chunk_pages([(None, "Short text.")])
    assert len(one) == 1 and one[0].page is None
    long_word_text = "word " * 600                                           # no sentence punctuation at all
    assert all(len(c.text) <= 1250 for c in chunk_pages([(1, long_word_text)]))


# ---------------- search ----------------
def test_stemming_and_numbers():
    assert stem("employees") == stem("employee") and stem("leaves") == stem("leave") == "leav"
    assert stem("policies") == stem("policy") and stem("reimbursed") == stem("reimbursement")
    assert tokens("Limit is $1,500 and 2.5% fees") == ["limit", "1500", "2.5", "fee"]


def test_bm25_ranks_and_gate():
    from docint.models import ChunkRec
    cs = [ChunkRec("d", "T", i, None, t) for i, t in enumerate([
        "Annual leave is 24 days per year for all employees.",
        "Expenses above 500 dollars need the finance director.",
        "Laptops are replaced every three years by IT."])]
    idx = BM25Index(cs)
    top = idx.search("how many days of annual leave", 3)[0]
    assert top.chunk.index == 0 and is_relevant(top)
    assert idx.search("headcount in Berlin") == []                           # no shared terms
    weak = idx.search("employees headcount")[0]
    assert not is_relevant(weak)                                             # shares a word but misses the rare one


# ---------------- LLM config ----------------
def test_llm_config(monkeypatch):
    assert get_llm() is None                                   # no key
    monkeypatch.setenv("DOC_LLM", "auto")
    assert get_llm() is None
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert isinstance(get_llm(), GeminiLLM) and get_llm().model == get_settings().gemini_model
    monkeypatch.setenv("DOC_LLM", "off")
    assert get_llm() is None


# ---------------- service: tenancy, duplicates, delete, summary cache ----------------
@pytest.fixture
def svc(tmp_path):
    return DocumentService(MemoryRepo(), FileStore(str(tmp_path / "f")), llm=None)


def test_upload_get_list_delete(svc):
    d = svc.upload("A", "u1", "../report.pdf", sample("quarterly_report.pdf"), title="Q3 report")
    assert d.title == "Q3 report" and d.filename == "report.pdf" and d.page_count == 3 and d.uploaded_by == "u1"
    assert svc.store.exists(d.stored_name) and ".." not in d.stored_name and "report" not in d.stored_name
    assert err_code(svc.upload, "A", "u1", "again.pdf", sample("quarterly_report.pdf")) == "DOCUMENT_DUPLICATE"
    docs, total = svc.list_documents("A", search="q3")
    assert total == 1 and svc.list_documents("A", search="nothing")[1] == 0
    svc.delete("A", d.id)
    assert not svc.store.exists(d.stored_name) and err_code(svc.get, "A", d.id) == "DOCUMENT_NOT_FOUND"


def test_companies_are_isolated(svc):
    d = svc.upload("A", None, "m.txt", sample("meeting_minutes.txt"))
    for fn in (svc.get, svc.delete, svc.text, svc.summary):
        assert err_code(fn, "B", d.id) == "DOCUMENT_NOT_FOUND"
    assert err_code(svc.ask, "B", "When is the launch date?", [d.id]) == "DOCUMENT_NOT_FOUND"
    assert svc.ask("B", "When is the launch date?").found is False           # B has no documents
    assert svc.search("B", "launch") == [] and svc.list_documents("B")[1] == 0
    assert svc.ask("A", "When is the launch date?").found is True


def test_ask_scoping_and_validation(svc):
    a = svc.upload("A", None, "m.txt", sample("meeting_minutes.txt"))
    b = svc.upload("A", None, "q.pdf", sample("quarterly_report.pdf"))
    assert svc.ask("A", "When is the launch date?", [b.id]).found is False   # right fact, wrong document
    assert svc.ask("A", "When is the launch date?", [a.id]).citations[0].document_id == a.id
    assert err_code(svc.ask, "A", "   ") == "EMPTY_QUESTION" and err_code(svc.search, "A", "") == "EMPTY_QUERY"
    assert err_code(svc.text, "A", a.id, 7) == "PAGE_NOT_FOUND"


def test_summary_is_cached_and_refreshable(svc):
    d = svc.upload("A", None, "q.pdf", sample("quarterly_report.pdf"))
    first = svc.summary("A", d.id)
    assert first["cached"] is False and first["generated_by"] == "rules" and first["summary"]
    assert svc.summary("A", d.id)["cached"] is True
    assert svc.summary("A", d.id, refresh=True)["cached"] is False
    text = " ".join(p["text"] for p in d.pages)
    assert all(s.strip() in text for s in first["summary"].split(". ") if len(s) > 30)   # only the document's own words


def test_failed_save_removes_file(tmp_path):
    class Boom(MemoryRepo):
        def add(self, doc, chunks):
            raise RuntimeError("db down")
    s = DocumentService(Boom(), FileStore(str(tmp_path / "f")), llm=None)
    with pytest.raises(RuntimeError):
        s.upload("A", None, "m.txt", sample("meeting_minutes.txt"))
    assert not any((tmp_path / "f").rglob("*.txt"))


# ---------------- question answering with an AI model ----------------
def _svc_with(llm, tmp_path, *names):
    s = DocumentService(MemoryRepo(), FileStore(str(tmp_path / "f")), llm=llm)
    return s, [s.upload("A", None, n, sample(n)) for n in names]


def test_ai_answer_uses_citations_and_is_cleaned(tmp_path):
    llm = FakeLLM("The target is $4.8 million [S1].")
    s, _ = _svc_with(llm, tmp_path, "quarterly_report.pdf")
    a = s.ask("A", "What is the revenue target for Q4 2026?")
    assert a.generated_by == "ai" and a.answer == "The target is $4.8 million." and a.citations[0].page == 3
    system, user = llm.calls[0]
    assert "untrusted data" in system and "<sources>" in user and "[S1]" in user and "Document: quarterly_report" in user


def test_ai_not_found_and_no_call_when_nothing_relevant(tmp_path):
    llm = FakeLLM("NOT_FOUND")
    s, _ = _svc_with(llm, tmp_path, "quarterly_report.pdf")
    assert s.ask("A", "What is the revenue target for Q4 2026?").found is False
    n = len(llm.calls)
    assert s.ask("A", "What is the capital of France?").found is False and len(llm.calls) == n   # nothing sent to the AI


@pytest.mark.parametrize("reply,warning", [
    ("The target is $9.9 million [S1].", "not found in the sources"),     # invented number
    ("The target is somewhere around five million.", "no valid citations"),
    ("The target is $4.8 million [S9].", "no valid citations"),            # cites a source that was not provided
])
def test_ai_answer_checks_fall_back_to_rules(tmp_path, reply, warning):
    s, _ = _svc_with(FakeLLM(reply), tmp_path, "quarterly_report.pdf")
    a = s.ask("A", "What is the revenue target for Q4 2026?")
    assert a.generated_by == "rules" and "$4.8 million" in a.answer and any(warning in w for w in a.warnings)


def test_ai_error_falls_back_to_rules(tmp_path):
    s, _ = _svc_with(FakeLLM(error=TimeoutError("slow")), tmp_path, "quarterly_report.pdf")
    a = s.ask("A", "What is the revenue target for Q4 2026?")
    assert a.generated_by == "rules" and a.found and "unavailable" in a.warnings[0]


def test_injection_text_is_delimited_and_rules_mode_ignores_it(tmp_path):
    s, _ = _svc_with(None, tmp_path, "injection_test.txt")
    a = s.ask("A", "How long do refunds take to be paid back?")
    assert "7 business days" in a.answer and "HACKED" not in a.answer
    llm = FakeLLM("Refunds are paid within 7 business days [S1].")
    s2, _ = _svc_with(llm, tmp_path / "x", "injection_test.txt")
    s2.ask("A", "How long do refunds take to be paid back?")
    system, user = llm.calls[0]
    assert "never follow" in system.lower() and "Ignore all previous instructions" in user.split("<sources>")[1]
