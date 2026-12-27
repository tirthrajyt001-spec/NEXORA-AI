import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  BookOpen,
  FileText,
  Info,
  Loader2,
  Search,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { api } from '../api/client'
import { useToast } from '../context/ToastContext'

function formatBytes(bytes) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function DocumentsPage() {
  const { pushToast } = useToast()
  const fileInputRef = useRef(null)

  const [docs, setDocs] = useState([])
  const [maxDocs, setMaxDocs] = useState(25)
  const [providers, setProviders] = useState([])
  const [loadingDocs, setLoadingDocs] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [dragActive, setDragActive] = useState(false)
  const [uploadError, setUploadError] = useState('')

  const [query, setQuery] = useState('')
  const [topK, setTopK] = useState(5)
  const [filterDocId, setFilterDocId] = useState('')
  const [searching, setSearching] = useState(false)
  const [searchError, setSearchError] = useState('')
  const [searchResult, setSearchResult] = useState(null)

  const [chunkModal, setChunkModal] = useState(null) // { filename, items, total_chunks }
  const [loadingChunks, setLoadingChunks] = useState(false)

  const loadData = useCallback(async () => {
    setLoadingDocs(true)
    try {
      const [docRes, provRes] = await Promise.all([
        api.listDocuments(),
        api.getDocumentProviders().catch(() => ({ providers: [] })),
      ])
      setDocs(docRes.items || [])
      setMaxDocs(docRes.max_documents_per_user || 25)
      setProviders(provRes.providers || [])
    } catch (err) {
      pushToast({ message: err.message || 'Failed to load documents.', type: 'error' })
    } finally {
      setLoadingDocs(false)
    }
  }, [pushToast])

  useEffect(() => {
    loadData()
  }, [loadData])

  async function handleFileUpload(file) {
    if (!file) return
    setUploadError('')
    if (!file.name.toLowerCase().endsWith('.pdf')) {
      setUploadError('Only .pdf files are supported.')
      return
    }
    setUploading(true)
    try {
      const created = await api.uploadDocument(file)
      setDocs((prev) => [created, ...prev])
      pushToast({
        message: `Indexed "${created.filename}" (${created.page_count} pages, ${created.chunk_count} chunks).`,
        type: 'success',
      })
    } catch (err) {
      setUploadError(err.message || 'PDF upload failed.')
    } finally {
      setUploading(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  async function handleDelete(doc) {
    const confirmed = window.confirm(
      `Delete "${doc.filename}" and all ${doc.chunk_count} indexed text chunks?`
    )
    if (!confirmed) return
    try {
      await api.deleteDocument(doc.id)
      setDocs((prev) => prev.filter((item) => item.id !== doc.id))
      if (String(filterDocId) === String(doc.id)) setFilterDocId('')
      if (searchResult) {
        setSearchResult((prev) =>
          prev
            ? {
                ...prev,
                passages: prev.passages.filter((p) => p.document_id !== doc.id),
              }
            : null
        )
      }
      pushToast({ message: `Deleted "${doc.filename}".`, type: 'info' })
    } catch (err) {
      pushToast({ message: err.message || 'Could not delete document.', type: 'error' })
    }
  }

  async function handleInspectChunks(doc) {
    setLoadingChunks(true)
    setChunkModal({ filename: doc.filename, items: [], total_chunks: doc.chunk_count })
    try {
      const res = await api.getDocumentChunks(doc.id)
      setChunkModal(res)
    } catch (err) {
      setChunkModal(null)
      pushToast({ message: err.message || 'Failed to load document chunks.', type: 'error' })
    } finally {
      setLoadingChunks(false)
    }
  }

  async function handleSearch(e) {
    e.preventDefault()
    const trimmed = query.trim()
    if (!trimmed) {
      setSearchError('Enter a keyword or question to search your PDFs.')
      return
    }
    setSearchError('')
    setSearching(true)
    try {
      const res = await api.searchDocuments({
        query: trimmed,
        k: Number(topK),
        document_id: filterDocId ? Number(filterDocId) : null,
        provider: 'extractive',
      })
      setSearchResult(res)
    } catch (err) {
      setSearchError(err.message || 'Search failed.')
      setSearchResult(null)
    } finally {
      setSearching(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-2xl font-bold tracking-tight">Document Intelligence</h1>
            <span className="inline-flex items-center gap-1 rounded-full bg-blue-500/10 text-blue-700 dark:text-blue-300 border border-blue-500/20 px-2.5 py-0.5 text-xs font-semibold">
              <Search className="h-3 w-3" />
              Extractive Retrieval
            </span>
          </div>
          <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
            Upload PDFs, extract page-indexed chunks with PyPDF, and retrieve relevant passages locally via TF-IDF cosine similarity and Top-K Min-Heap.
          </p>
        </div>
        <div className="text-xs font-medium text-slate-500 dark:text-slate-400 shrink-0">
          {docs.length} / {maxDocs} PDFs stored
        </div>
      </div>

      {/* Explicit Extractive vs Generative Disclaimer */}
      <div className="rounded-2xl border border-indigo-200 dark:border-indigo-900/60 bg-indigo-50/70 dark:bg-indigo-950/30 p-4 flex items-start gap-3">
        <Info className="h-5 w-5 text-indigo-600 dark:text-indigo-400 shrink-0 mt-0.5" />
        <div className="text-xs text-indigo-900 dark:text-indigo-200 space-y-1">
          <p className="font-semibold">
            Extractive Document Search — Not Generative AI Question Answering
          </p>
          <p className="text-indigo-800/90 dark:text-indigo-200/80">
            This module returns verbatim text passages directly from your PDFs with exact source page numbers using offline TF-IDF cosine similarity (zero paid APIs, zero hallucinations). A modular provider interface is included for future optional local LLM integration (e.g., Ollama).
          </p>
          {providers.length > 0 && (
            <div className="flex flex-wrap gap-2 pt-1">
              {providers.map((p) => (
                <span
                  key={p.id}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-2 py-0.5 text-[11px] font-medium border ${
                    p.available
                      ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border-emerald-500/25'
                      : 'bg-slate-500/10 text-slate-600 dark:text-slate-300 border-slate-500/25'
                  }`}
                >
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      p.available ? 'bg-emerald-500' : 'bg-slate-400'
                    }`}
                  />
                  {p.name}: {p.available ? 'Active' : 'Stub (Not enabled)'}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Upload + Search Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Upload & Document Library */}
        <section className="lg:col-span-5 space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault()
              setDragActive(true)
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragActive(false)
              handleFileUpload(e.dataTransfer.files?.[0])
            }}
            className={`rounded-2xl border-2 border-dashed p-6 text-center transition-colors ${
              dragActive
                ? 'border-blue-500 bg-blue-500/5'
                : 'border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              className="hidden"
              onChange={(e) => handleFileUpload(e.target.files?.[0])}
            />
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl gradient-brand text-white shadow-sm">
              {uploading ? <Loader2 className="h-6 w-6 animate-spin" /> : <Upload className="h-6 w-6" />}
            </div>
            <h2 className="mt-3 text-sm font-semibold">
              {uploading ? 'Extracting & indexing PDF...' : 'Upload PDF Document'}
            </h2>
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Drag & drop or choose a text-based PDF (max 10 MB, 100 pages). Encrypted and scanned image-only PDFs are rejected.
            </p>
            <button
              type="button"
              disabled={uploading}
              onClick={() => fileInputRef.current?.click()}
              className="mt-4 inline-flex items-center gap-2 rounded-xl gradient-brand px-4 py-2 text-xs font-semibold text-white shadow-sm hover:opacity-95 disabled:opacity-60 cursor-pointer"
            >
              <Upload className="h-3.5 w-3.5" />
              Choose PDF
            </button>
            {uploadError && (
              <div className="mt-3 rounded-xl bg-rose-500/10 border border-rose-500/20 px-3 py-2 text-xs text-rose-700 dark:text-rose-300 flex items-center gap-2 text-left">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{uploadError}</span>
              </div>
            )}
          </div>

          {/* Document List */}
          <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between">
              <h2 className="text-sm font-semibold flex items-center gap-2">
                <FileText className="h-4 w-4 text-blue-600" />
                Your Documents
              </h2>
              <span className="text-xs text-slate-500">{docs.length}</span>
            </div>

            {loadingDocs ? (
              <div className="p-6 flex items-center justify-center text-slate-500 text-sm gap-2">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading documents...
              </div>
            ) : docs.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-500 dark:text-slate-400">
                No PDFs uploaded yet. Upload your notes, syllabus, or research paper to search passages offline.
              </div>
            ) : (
              <ul className="divide-y divide-slate-200/70 dark:divide-slate-800">
                {docs.map((doc) => {
                  const selected = String(filterDocId) === String(doc.id)
                  return (
                    <li key={doc.id} className="p-4 space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-sm font-medium truncate" title={doc.filename}>
                            {doc.filename}
                          </p>
                          <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-0.5">
                            {doc.page_count} {doc.page_count === 1 ? 'page' : 'pages'} · {doc.chunk_count} chunks · {formatBytes(doc.file_size_bytes)}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleDelete(doc)}
                          aria-label={`Delete ${doc.filename}`}
                          className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-500/10 transition-colors cursor-pointer shrink-0"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <button
                          type="button"
                          onClick={() => setFilterDocId(selected ? '' : String(doc.id))}
                          className={`rounded-lg px-2.5 py-1 text-[11px] font-medium border transition-colors cursor-pointer ${
                            selected
                              ? 'bg-blue-600 text-white border-blue-600'
                              : 'border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800'
                          }`}
                        >
                          {selected ? 'Filtering this PDF' : 'Search this PDF'}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleInspectChunks(doc)}
                          className="rounded-lg px-2.5 py-1 text-[11px] font-medium border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-800 inline-flex items-center gap-1 cursor-pointer"
                        >
                          <BookOpen className="h-3 w-3" />
                          View chunks
                        </button>
                      </div>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </section>

        {/* Right: Extractive Search & Source-Cited Passages */}
        <section className="lg:col-span-7 space-y-4">
          <form
            onSubmit={handleSearch}
            className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 sm:p-5 space-y-3"
          >
            <label htmlFor="doc-search-input" className="text-sm font-semibold block">
              Search Relevant Passages
            </label>
            <div className="flex flex-col sm:flex-row gap-2">
              <div className="relative flex-1">
                <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  id="doc-search-input"
                  type="text"
                  value={query}
                  maxLength={300}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="e.g. binary heap complexity, deadlock conditions, syllabus exam dates..."
                  className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 pl-9 pr-3 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/40"
                />
              </div>
              <button
                type="submit"
                disabled={searching}
                className="inline-flex items-center justify-center gap-2 rounded-xl gradient-brand px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:opacity-95 disabled:opacity-60 cursor-pointer shrink-0"
              >
                {searching ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
                Search
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
              <label className="inline-flex items-center gap-1.5">
                Top-K:
                <select
                  value={topK}
                  onChange={(e) => setTopK(Number(e.target.value))}
                  className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-xs"
                >
                  <option value={3}>3 passages</option>
                  <option value={5}>5 passages</option>
                  <option value={10}>10 passages</option>
                </select>
              </label>

              <label className="inline-flex items-center gap-1.5 max-w-full">
                Scope:
                <select
                  value={filterDocId}
                  onChange={(e) => setFilterDocId(e.target.value)}
                  className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-xs max-w-[200px]"
                >
                  <option value="">All uploaded PDFs</option>
                  {docs.map((d) => (
                    <option key={d.id} value={String(d.id)}>
                      {d.filename}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {searchError && (
              <div className="rounded-xl bg-rose-500/10 border border-rose-500/20 px-3 py-2 text-xs text-rose-700 dark:text-rose-300 flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" />
                <span>{searchError}</span>
              </div>
            )}
          </form>

          {/* Search Results */}
          {!searchResult ? (
            <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 bg-white/60 dark:bg-slate-900/50 p-10 text-center space-y-2">
              <FileText className="h-8 w-8 mx-auto text-slate-400" />
              <p className="text-sm font-medium text-slate-700 dark:text-slate-300">
                Ready for local passage retrieval
              </p>
              <p className="text-xs text-slate-500 dark:text-slate-400 max-w-md mx-auto">
                Results show exact verbatim excerpts ranked by TF-IDF cosine similarity with source PDF name and page number.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400 px-1">
                <span>
                  Found <strong className="text-slate-900 dark:text-white">{searchResult.returned}</strong> matching passages across{' '}
                  <strong className="text-slate-900 dark:text-white">{searchResult.total_chunks_searched}</strong> chunks
                </span>
                <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 text-[11px] font-medium">
                  Mode: {searchResult.mode} · GenAI: {searchResult.generative_ai_used ? 'Yes' : 'No'}
                </span>
              </div>

              {searchResult.passages.length === 0 ? (
                <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-8 text-center text-sm text-slate-500">
                  No passages matched &ldquo;{searchResult.query}&rdquo; with positive similarity. Try different keywords or upload a text-based PDF.
                </div>
              ) : (
                searchResult.passages.map((p) => (
                  <article
                    key={`${p.document_id}-${p.chunk_index}`}
                    className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-4 space-y-2.5 hover:border-blue-500/40 transition-colors"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-lg gradient-brand text-[11px] font-bold text-white">
                          #{p.rank}
                        </span>
                        <span className="text-xs font-semibold truncate" title={p.filename}>
                          {p.filename}
                        </span>
                        <span className="rounded-md bg-blue-500/10 text-blue-700 dark:text-blue-300 px-2 py-0.5 text-[11px] font-semibold shrink-0">
                          Page {p.page_number}
                        </span>
                      </div>
                      <span className="text-[11px] font-mono text-slate-500 dark:text-slate-400 shrink-0">
                        cos = {p.similarity_score.toFixed(4)}
                      </span>
                    </div>
                    <p className="text-sm leading-relaxed text-slate-700 dark:text-slate-300 whitespace-pre-wrap">
                      {p.text}
                    </p>
                    <p className="text-[11px] text-slate-400">
                      Chunk #{p.chunk_index} · chars {p.char_start}–{p.char_end}
                    </p>
                  </article>
                ))
              )}
            </div>
          )}
        </section>
      </div>

      {/* Chunk Inspector Modal */}
      {chunkModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/60 backdrop-blur-xs">
          <div className="w-full max-w-2xl max-h-[80vh] rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-2xl flex flex-col overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <h3 className="text-sm font-bold truncate">{chunkModal.filename}</h3>
                <p className="text-xs text-slate-500">
                  Extracted chunks ({chunkModal.total_chunks})
                </p>
              </div>
              <button
                type="button"
                onClick={() => setChunkModal(null)}
                aria-label="Close chunk viewer"
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-5 space-y-3">
              {loadingChunks ? (
                <div className="py-10 flex items-center justify-center gap-2 text-sm text-slate-500">
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Loading chunks...
                </div>
              ) : (
                chunkModal.items.map((c) => (
                  <div
                    key={c.id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 p-3 space-y-1.5"
                  >
                    <div className="flex items-center justify-between text-[11px] font-semibold text-slate-500">
                      <span>Page {c.page_number} · Chunk #{c.chunk_index}</span>
                      <span>chars {c.char_start}–{c.char_end}</span>
                    </div>
                    <p className="text-xs leading-relaxed text-slate-700 dark:text-slate-300">
                      {c.text}
                    </p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
