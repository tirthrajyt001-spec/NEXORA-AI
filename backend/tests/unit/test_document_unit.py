"""Unit tests for Document Intelligence helpers, chunking, and provider interface."""

from io import BytesIO
import unicodedata

import pytest
from pypdf import PdfWriter

from app.core.exceptions import AppException
from app.services.doc_providers import (
    ExtractivePassageProvider,
    OllamaProviderStub,
    ProviderUnavailableError,
    RetrievedPassage,
    get_answer_provider,
    list_answer_providers,
)
from app.services.document_service import (
    chunk_pages,
    extract_pdf_pages,
    normalize_page_text,
    sanitize_pdf_filename,
)


def make_text_pdf(page_texts: list[str], *, encrypt_password: str | None = None) -> bytes:
    """Build a minimal valid multi-page PDF with real searchable ASCII text (no extra deps)."""
    objects: list[bytes] = []

    def add_obj(data: bytes) -> int:
        objects.append(data)
        return len(objects)

    catalog_id = add_obj(b"")  # placeholder 1
    pages_id = add_obj(b"")    # placeholder 2
    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    page_ids: list[int] = []
    for text in page_texts:
        safe = (
            text.replace("\\", "\\\\")
            .replace("(", "\\(")
            .replace(")", "\\)")
        )
        stream = f"BT /F1 12 Tf 50 700 Td ({safe}) Tj ET".encode("latin-1")
        content_obj = (
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )
        content_id = add_obj(content_obj)
        page_obj = (
            f"<< /Type /Page /Parent {pages_id} 0 R "
            f"/MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        page_ids.append(add_obj(page_obj))

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"
    ).encode("ascii")
    objects[catalog_id - 1] = (
        f"<< /Type /Catalog /Pages {pages_id} 0 R >>"
    ).encode("ascii")

    out = BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(f"{idx} 0 obj\n".encode("ascii"))
        out.write(obj)
        out.write(b"\nendobj\n")

    xref_pos = out.tell()
    out.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(f"{off:010d} 00000 n \n".encode("ascii"))
    out.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    raw = out.getvalue()

    if encrypt_password:
        from pypdf import PdfReader

        writer = PdfWriter(clone_from=PdfReader(BytesIO(raw)))
        writer.encrypt(encrypt_password)
        enc_buf = BytesIO()
        writer.write(enc_buf)
        return enc_buf.getvalue()

    return raw


def test_sanitize_pdf_filename_strips_traversal_and_validates_extension() -> None:
    assert sanitize_pdf_filename("../../secret/notes.pdf") == "notes.pdf"
    assert sanitize_pdf_filename(r"C:\Users\alice\docs\dsa.pdf") == "dsa.pdf"
    assert sanitize_pdf_filename("report\x00name.pdf") == "reportname.pdf"
    long_name = "a" * 220 + ".pdf"
    cleaned = sanitize_pdf_filename(long_name)
    assert cleaned.endswith(".pdf") and len(cleaned) <= 180

    with pytest.raises(AppException):
        sanitize_pdf_filename("malware.exe")
    with pytest.raises(AppException):
        sanitize_pdf_filename("")


def test_normalize_and_chunk_pages_preserve_page_refs_and_overlap() -> None:
    hindi_nfc = "डेटा स्ट्रक्चर नोट्स"
    hindi_nfd = unicodedata.normalize("NFD", hindi_nfc)
    assert normalize_page_text(hindi_nfd) == hindi_nfc

    p1 = " ".join([f"alpha{i}" for i in range(45)])
    p2 = " ".join([f"beta{i}" for i in range(12)])
    chunks = chunk_pages([(1, p1), (2, p2)], chunk_size=120, chunk_overlap=30)

    assert len(chunks) >= 3
    p1_chunks = [c for c in chunks if c.page_number == 1]
    p2_chunks = [c for c in chunks if c.page_number == 2]
    assert len(p1_chunks) >= 2
    assert len(p2_chunks) == 1
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    # Verify exact char offsets match source text
    for c in p1_chunks:
        assert p1[c.char_start : c.char_end].strip() == c.text


def test_extract_pdf_pages_rejects_corrupt_encrypted_empty_and_too_many_pages() -> None:
    with pytest.raises(AppException) as corrupt:
        extract_pdf_pages(b"%PDF-1.4 totally broken", max_pages=10)
    assert corrupt.value.error_code == "CORRUPT_PDF"

    encrypted = make_text_pdf(["secret page"], encrypt_password="pw123")
    with pytest.raises(AppException) as enc:
        extract_pdf_pages(encrypted, max_pages=10)
    assert enc.value.error_code == "ENCRYPTED_PDF"

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    blank_buf = BytesIO()
    writer.write(blank_buf)
    with pytest.raises(AppException) as blank:
        extract_pdf_pages(blank_buf.getvalue(), max_pages=10)
    assert blank.value.error_code == "NO_EXTRACTABLE_TEXT"

    two_pages = make_text_pdf(["Page one content", "Page two content"])
    with pytest.raises(AppException) as too_many:
        extract_pdf_pages(two_pages, max_pages=1)
    assert too_many.value.error_code == "PDF_TOO_MANY_PAGES"


def test_provider_interface_distinguishes_extractive_from_future_ollama() -> None:
    providers = {p.provider_id: p for p in list_answer_providers()}
    assert set(providers.keys()) == {"extractive", "ollama"}

    extractive = get_answer_provider("extractive")
    assert isinstance(extractive, ExtractivePassageProvider)
    assert extractive.is_available() is True
    sample = [
        RetrievedPassage(
            rank=1,
            document_id=1,
            filename="notes.pdf",
            page_number=2,
            chunk_index=1,
            char_start=0,
            char_end=20,
            similarity_score=0.75,
            text="Binary heap peek O1.",
        )
    ]
    res = extractive.build_response("heap peek", sample)
    assert res.mode == "extractive_retrieval"
    assert res.generative_ai_used is False
    assert res.answer is None
    assert "no generative ai" in res.disclaimer.lower()

    ollama = get_answer_provider("ollama")
    assert isinstance(ollama, OllamaProviderStub)
    assert ollama.is_available() is False
    with pytest.raises(ProviderUnavailableError):
        ollama.build_response("heap peek", sample)
