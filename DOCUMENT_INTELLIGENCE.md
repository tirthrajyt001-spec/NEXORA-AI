# NEXORA AI — Document Intelligence Module

> **Cost:** ₹0 / $0 (100% free & open-source: `pypdf`, `scikit-learn`, custom `TopKMinHeap`; zero paid APIs or external network calls)  
> **Mode:** **Extractive Document Retrieval ONLY** — returns verbatim text passages with source page references. It does **not** perform generative AI question answering.

---

## 1. Extractive Retrieval vs. Generative AI QA

| Aspect | Extractive Retrieval (Implemented) | Generative AI QA (Future Optional) |
|---|---|---|
| **How it works** | Splits PDFs into page-scoped chunks, vectorizes with local TF-IDF (`word` + `char_wb`), ranks by cosine similarity via `TopKMinHeap` | Feeds retrieved passages into an LLM (e.g., Ollama) to synthesize natural-language prose |
| **Output** | Verbatim PDF excerpts (`answer: null`), `document_id`, `filename`, `page_number`, `char_start`/`char_end`, `similarity_score` | Paraphrased / synthesized answer grounded on passages |
| **External API / GPU** | None required (runs offline on CPU) | Requires local Ollama model or LLM endpoint |
| **Hallucination Risk** | None (exact quotes from uploaded PDFs only) | Possible if LLM extrapolates beyond passages |
| **API Metadata** | `mode: "extractive_retrieval"`, `generative_ai_used: false` | `mode: "generative_qa"`, `generative_ai_used: true` |

---

## 2. Modular Provider Interface

Implemented in [doc_providers.py](backend/app/services/doc_providers.py):

- `DocumentAnswerProvider` (ABC): defines `provider_id`, `display_name`, `mode`, `generative_ai`, `is_available()`, and `build_response(query, passages)`.
- `ExtractivePassageProvider` (**Active default**): returns verbatim retrieved passages with an explicit disclaimer stating no generative AI was used.
- `OllamaProviderStub` (**Future extension placeholder**): makes **zero** network calls, reports `is_available() == False`, and returns `503 PROVIDER_UNAVAILABLE` if requested.

To plug in Ollama later, implement an HTTP call to `http://127.0.0.1:11434/api/generate` inside a subclass of `DocumentAnswerProvider` passing the top-K `RetrievedPassage` list as grounded context.

---

## 3. Pipeline & Data Flow

1. **Secure Upload Validation** ([document_service.py](backend/app/services/document_service.py)):
   - Sanitizes filename (strips POSIX `/` and Windows `\` path traversal, control chars, null bytes; enforces `.pdf`, max 180 chars).
   - Validates MIME type (`application/pdf`, `application/x-pdf`, or `application/octet-stream` verified by magic bytes).
   - Streams upload in `64 KiB` chunks enforcing `max_pdf_size_bytes = 10 MB` (`413 Payload Too Large`).
   - Verifies `%PDF-` magic header (`422`).
   - Enforces per-user quota (`max_documents_per_user = 25`, `409 Conflict`).
   - Stores files under `backend/data/documents/user_{user_id}/{uuid}.pdf` (git-ignored; resolved path verified inside `documents_dir`). Never exposes `storage_key` or disk paths in API responses.
2. **PyPDF Extraction (`pypdf==7.4.2`)**:
   - Rejects corrupt/unparseable PDFs (`422 CORRUPT_PDF`), encrypted PDFs (`422 ENCRYPTED_PDF`), zero-page PDFs (`422`), `> 100` pages (`422 PDF_TOO_MANY_PAGES`), and scanned/image-only PDFs with zero extractable text (`422 NO_EXTRACTABLE_TEXT`).
   - Applies Unicode `NFC` normalization per page preserving Devanagari matras.
3. **Page-Scoped Overlapping Chunking**:
   - Chunks each page independently (`chunk_size=700`, `chunk_overlap=120`, word-boundary aware) so every chunk references one exact `page_number` plus `char_start` and `char_end` offsets.
4. **Per-User TF-IDF Cosine Search + `TopKMinHeap`**:
   - Loads chunks strictly scoped by `current_user.id` (and optional owned `document_id`, `404` otherwise).
   - Uses Devanagari-safe `FeatureUnion` (`word (1,2)` + `char_wb (3,5)`) TF-IDF fitted on **only** the authenticated user's chunks.
   - Ranks positive-similarity matches with pure-Python `select_top_k` (`TopKMinHeap`, `O(n log k)` time, `O(k)` space).
5. **Deletion**:
   - `DELETE /api/v1/documents/{document_id}` deletes the `Document` row (cascading all `DocumentChunk` rows) and removes the physical PDF file on disk.

---

## 4. REST API Endpoints (`/api/v1/documents`)

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/v1/documents/providers` | Public | List active extractive provider & Ollama stub status |
| `POST` | `/api/v1/documents/upload` | Required | Validate, extract, chunk, and persist PDF (`201`) |
| `GET` | `/api/v1/documents` | Required | List authenticated user's uploaded PDFs |
| `GET` | `/api/v1/documents/{document_id}` | Required | Get document metadata (`404` if not owned) |
| `GET` | `/api/v1/documents/{document_id}/chunks` | Required | Inspect extracted page-referenced chunks (`404` if not owned) |
| `POST` | `/api/v1/documents/search` | Required | Top-K extractive passage retrieval (`k: 1..20`, `query: 1..300`) |
| `DELETE` | `/api/v1/documents/{document_id}` | Required | Delete document, chunks, and PDF file (`204`) |

Frontend route: **`/documents`** ([DocumentsPage.jsx](frontend/src/pages/DocumentsPage.jsx)).

---

## 5. Verification

- **Pytest (`62 passed, 34 warnings in 21.35s`, `95%` total coverage):**
  - `app/api/v1/documents.py`: `100%`
  - `app/db/models/document.py`: `100%`
  - `app/repositories/document_repo.py`: `100%`
  - `app/schemas/document.py`: `99%`
  - `app/services/doc_providers.py`: `98%`
  - `app/services/document_service.py`: `92%`
- **Frontend:** `oxlint` `0 errors, 7 warnings` · `vite build` `built in 1.62s` (`dist/assets/index-DcXFeG40.js` `861.08 kB`, gzip `244.98 kB`).

---

## 6. Known Limitations

- **No OCR for Scanned PDFs:** Image-only PDFs contain no embedded text stream and are rejected with `422 NO_EXTRACTABLE_TEXT`.
- **No Generative Answer Synthesis:** Extractive retrieval returns matching verbatim passages rather than paraphrased answers. Synonyms without lexical/subword overlap may be missed compared to dense embeddings.
- **On-the-Fly TF-IDF Vectorization:** TF-IDF matrices are built per query over the authenticated user's chunks. This is fast for the local limit (`25 PDFs × 100 pages`), though precomputed/cached vectors or `sentence-transformers` + `faiss-cpu` would scale better for large corpora.
- **Local Disk Storage:** Files are stored locally inside `backend/data/documents/user_{id}/` (no virus scanning, no cloud object storage).
- **Encrypted PDFs Rejected:** Password-protected PDFs are not decrypted or indexed.
- **Complex PDF Layouts:** Multi-column tables, headers/footers, or mathematical symbols may extract out of visual reading order depending on how the PDF stream encodes them.
- **Search Quality Not Benchmarked:** Retrieval quality has not been evaluated on a labeled IR dataset (e.g., Recall@K / MRR).
