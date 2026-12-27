"""Integration tests for Document Intelligence API (upload, search, isolation, deletion)."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from tests.conftest import register_and_get_headers
from tests.unit.test_document_unit import make_text_pdf


def test_document_upload_chunk_search_page_ref_and_delete(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    docs_dir = tmp_path / "docs_storage"
    settings = get_settings()
    monkeypatch.setattr(settings, "documents_dir", str(docs_dir))

    headers, _ = register_and_get_headers(
        client, email="doc_alice@example.com", full_name="Alice Docs"
    )

    # Check providers endpoint clearly marks extractive active and ollama stub unavailable
    prov = client.get("/api/v1/documents/providers")
    assert prov.status_code == 200
    prov_map = {p["id"]: p for p in prov.json()["providers"]}
    assert prov_map["extractive"]["available"] is True
    assert prov_map["extractive"]["generative_ai"] is False
    assert prov_map["ollama"]["available"] is False
    assert prov_map["ollama"]["generative_ai"] is True

    # Build a 2-page PDF with distinct topics on page 1 vs page 2
    pdf_bytes = make_text_pdf(
        [
            "Binary max heap supports priority queue operations push pop and peek efficiently.",
            "Database normalization removes redundancy using first second and third normal forms.",
        ]
    )

    upload = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("../cs_notes.pdf", pdf_bytes, "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    doc = upload.json()
    assert doc["filename"] == "cs_notes.pdf"
    assert doc["page_count"] == 2
    assert doc["chunk_count"] >= 2
    assert "storage_key" not in doc

    stored_files = list(docs_dir.rglob("*.pdf"))
    assert len(stored_files) == 1

    # List & inspect chunks
    listed = client.get("/api/v1/documents", headers=headers).json()
    assert listed["total"] == 1
    chunks = client.get(f"/api/v1/documents/{doc['id']}/chunks", headers=headers).json()
    assert chunks["total_chunks"] == doc["chunk_count"]

    # Search targeting Page 2 content
    search_p2 = client.post(
        "/api/v1/documents/search",
        headers=headers,
        json={"query": "database normalization normal forms", "k": 2, "provider": "extractive"},
    )
    assert search_p2.status_code == 200
    body = search_p2.json()
    assert body["mode"] == "extractive_retrieval"
    assert body["generative_ai_used"] is False
    assert body["answer"] is None
    assert body["returned"] >= 1
    assert body["passages"][0]["page_number"] == 2
    assert body["passages"][0]["filename"] == "cs_notes.pdf"
    assert body["passages"][0]["similarity_score"] > 0

    # Requesting Ollama stub returns clean 503
    ollama_res = client.post(
        "/api/v1/documents/search",
        headers=headers,
        json={"query": "binary heap", "k": 2, "provider": "ollama"},
    )
    assert ollama_res.status_code == 503

    # Delete removes DB row, chunks, AND physical PDF file on disk
    deleted = client.delete(f"/api/v1/documents/{doc['id']}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/documents/{doc['id']}", headers=headers).status_code == 404
    assert list(docs_dir.rglob("*.pdf")) == []


def test_document_upload_security_rejections_and_size_quota(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "documents_dir", str(tmp_path / "sec_docs"))
    monkeypatch.setattr(settings, "max_pdf_size_bytes", 1024)
    monkeypatch.setattr(settings, "max_documents_per_user", 1)

    headers, _ = register_and_get_headers(
        client, email="doc_sec@example.com", full_name="Sec User"
    )

    # Wrong extension
    assert client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("notes.txt", b"%PDF-1.4 fake", "application/pdf")},
    ).status_code == 422

    # Wrong MIME type
    assert client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("notes.pdf", b"%PDF-1.4 fake", "image/png")},
    ).status_code == 422

    # Fake PDF header
    assert client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("fake.pdf", b"NOT_A_PDF_CONTENT", "application/pdf")},
    ).status_code == 422

    # Oversized file (> 1024 bytes) -> 413
    assert client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("big.pdf", b"%PDF-1.4 " + b"x" * 1500, "application/pdf")},
    ).status_code == 413

    # One valid PDF succeeds, second hits quota (409)
    valid_pdf = make_text_pdf(["Hello searchable PDF world."])
    assert len(valid_pdf) < 1024
    r1 = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("ok.pdf", valid_pdf, "application/pdf")},
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        files={"file": ("second.pdf", valid_pdf, "application/pdf")},
    )
    assert r2.status_code == 409


def test_document_strict_per_user_isolation(
    client: TestClient,
    tmp_path: Path,
    monkeypatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "documents_dir", str(tmp_path / "iso_docs"))

    ha, _ = register_and_get_headers(client, email="iso_doc_a@example.com", full_name="Alice")
    hb, _ = register_and_get_headers(client, email="iso_doc_b@example.com", full_name="Bob")

    pdf_a = make_text_pdf(["Confidential project aurora encryption blueprint details."])
    doc_a = client.post(
        "/api/v1/documents/upload",
        headers=ha,
        files={"file": ("aurora_secret.pdf", pdf_a, "application/pdf")},
    ).json()

    # Bob sees zero documents and cannot search, read, inspect chunks, or delete Alice's PDF
    assert client.get("/api/v1/documents", headers=hb).json()["total"] == 0
    assert client.get(f"/api/v1/documents/{doc_a['id']}", headers=hb).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_a['id']}/chunks", headers=hb).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc_a['id']}", headers=hb).status_code == 404

    bob_search_all = client.post(
        "/api/v1/documents/search",
        headers=hb,
        json={"query": "aurora encryption blueprint", "k": 5},
    ).json()
    assert bob_search_all["total_chunks_searched"] == 0
    assert bob_search_all["passages"] == []

    bob_search_targeted = client.post(
        "/api/v1/documents/search",
        headers=hb,
        json={"query": "aurora", "k": 5, "document_id": doc_a["id"]},
    )
    assert bob_search_targeted.status_code == 404

    # Alice's document still exists untouched
    assert client.get(f"/api/v1/documents/{doc_a['id']}", headers=ha).status_code == 200
