import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  Cpu,
  Database,
  Hash,
  Layers,
  Search,
  Sparkles,
} from 'lucide-react'
import { api } from '../api/client'
import { useToast } from '../context/ToastContext'
import {
  Button,
  Card,
  CategoryBadge,
  EmptyState,
  PriorityBadge,
  StatusPill,
} from '../components/ui/Primitives'
import { formatDeadline } from '../utils/format'

export function SearchPage() {
  const { pushToast } = useToast()
  const inputRef = useRef(null)

  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [activeIndex, setActiveIndex] = useState(-1)
  const [selectedTask, setSelectedTask] = useState(null)
  const [similar, setSimilar] = useState([])
  const [dsaStatus, setDsaStatus] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    inputRef.current?.focus()
    api.getDsaStatus().then(setDsaStatus).catch(() => {})
  }, [])

  useEffect(() => {
    const trimmed = query.trim()
    if (!trimmed) {
      setResults([])
      setActiveIndex(-1)
      setError('')
      return
    }

    let cancelled = false
    const timer = window.setTimeout(async () => {
      setSearching(true)
      setError('')
      try {
        const res = await api.autocomplete(trimmed, 12)
        if (!cancelled) {
          setResults(res.suggestions || [])
          setActiveIndex(res.suggestions?.length ? 0 : -1)
        }
      } catch (err) {
        if (!cancelled) setError(err.message || 'Search failed.')
      } finally {
        if (!cancelled) setSearching(false)
      }
    }, 150)

    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [query])

  async function selectSuggestion(suggestion) {
    try {
      const [task, sim] = await Promise.all([
        api.getTask(suggestion.task_id),
        api.getSimilarTasks(suggestion.task_id, 4),
      ])
      setSelectedTask(task)
      setSimilar(sim.items || [])
    } catch (err) {
      pushToast({ message: err.message || 'Could not load task.', type: 'error' })
    }
  }

  function handleKeyDown(e) {
    if (!results.length) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActiveIndex((prev) => (prev + 1) % results.length)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActiveIndex((prev) => (prev <= 0 ? results.length - 1 : prev - 1))
    } else if (e.key === 'Enter' && activeIndex >= 0) {
      e.preventDefault()
      selectSuggestion(results[activeIndex])
    } else if (e.key === 'Escape') {
      setQuery('')
      setResults([])
    }
  }

  async function handleCompleteSelected() {
    if (!selectedTask) return
    try {
      const updated = await api.completeTask(selectedTask.id)
      setSelectedTask(updated)
      pushToast({ message: `Completed "${updated.title}"` })
      api.getDsaStatus().then(setDsaStatus).catch(() => {})
    } catch (err) {
      pushToast({ message: err.message, type: 'error' })
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Intelligent Search</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          Real-time prefix autocomplete powered by your isolated Trie, iterative DFS, and HashMap.
        </p>
      </div>

      {/* Live DSA Diagnostics Strip */}
      {dsaStatus && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { icon: Cpu, label: 'Trie Nodes', value: dsaStatus.trie_node_count },
            { icon: Database, label: 'Indexed Tasks', value: dsaStatus.trie_indexed_tasks },
            { icon: Layers, label: 'Heap Pending Size', value: dsaStatus.priority_queue_size },
            {
              icon: Hash,
              label: 'HashMap Load Factor',
              value: `${dsaStatus.task_hashmap?.load_factor ?? 0} (cap ${dsaStatus.task_hashmap?.capacity ?? 0})`,
            },
          ].map(({ icon: Icon, label, value }) => (
            <Card key={label} className="p-3.5 flex items-center gap-3">
              <div className="p-2 rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-400">
                <Icon className="h-4 w-4" />
              </div>
              <div className="min-w-0">
                <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">{label}</p>
                <p className="text-sm font-bold truncate">{value}</p>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Search Box */}
      <Card className="p-4 sm:p-6 space-y-4">
        <div className="relative">
          <Search className="h-5 w-5 text-blue-500 absolute left-4 top-1/2 -translate-y-1/2" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDown}
            aria-label="Search tasks using Trie autocomplete"
            placeholder="Type any prefix (e.g. 'dsa', 'exam', 'bill', 'alg')..."
            className="w-full rounded-2xl border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 pl-12 pr-20 py-3.5 text-sm sm:text-base focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
          />
          {query && (
            <button
              type="button"
              onClick={() => {
                setQuery('')
                setResults([])
                inputRef.current?.focus()
              }}
              className="absolute right-4 top-1/2 -translate-y-1/2 text-xs font-medium text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 cursor-pointer"
            >
              Clear
            </button>
          )}
        </div>

        <p className="text-xs text-slate-500 dark:text-slate-400">
          Use <kbd className="rounded border border-slate-300 dark:border-slate-700 px-1">↑</kbd>{' '}
          <kbd className="rounded border border-slate-300 dark:border-slate-700 px-1">↓</kbd> to
          navigate and <kbd className="rounded border border-slate-300 dark:border-slate-700 px-1">Enter</kbd>{' '}
          to inspect a match.
        </p>

        {error && (
          <div role="alert" className="rounded-xl bg-rose-50 dark:bg-rose-950/40 px-3.5 py-2.5 text-sm text-rose-600 dark:text-rose-300">
            {error}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 pt-2">
          {/* Suggestions */}
          <div className="space-y-2">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              {searching ? 'Searching Trie...' : `Suggestions (${results.length})`}
            </h2>

            {!query.trim() ? (
              <EmptyState
                icon={Search}
                title="Start typing to traverse your Trie"
                description="Full titles, individual words, and tags are indexed per user and searched via iterative DFS."
              />
            ) : results.length === 0 && !searching ? (
              <EmptyState
                icon={Search}
                title="No prefix matches"
                description={`No tasks matched "${query}". Try a shorter prefix or create a new task.`}
              />
            ) : (
              <div className="space-y-2">
                {results.map((item, idx) => (
                  <button
                    key={item.task_id}
                    type="button"
                    onClick={() => selectSuggestion(item)}
                    className={`w-full text-left rounded-xl border p-3.5 transition-all cursor-pointer ${
                      idx === activeIndex || selectedTask?.id === item.task_id
                        ? 'border-blue-500 bg-blue-500/8'
                        : 'border-slate-200 dark:border-slate-800 hover:border-blue-400/50 bg-white dark:bg-slate-900'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold truncate">{item.title}</p>
                      <span className="shrink-0 rounded-full bg-violet-500/10 px-2 py-0.5 text-[10px] font-semibold text-violet-600 dark:text-violet-300">
                        score {item.score}
                      </span>
                    </div>
                    <div className="mt-1.5 flex flex-wrap items-center gap-2 text-xs">
                      <PriorityBadge priority={item.priority} />
                      <CategoryBadge category={item.category} />
                      <span className="text-slate-400">
                        matched: <strong className="text-slate-600 dark:text-slate-300">{item.matched_token}</strong>
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Detail + Similar */}
          <div className="space-y-3">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Task Inspector & Similar Tasks
            </h2>

            {selectedTask ? (
              <Card className="p-5 space-y-4 bg-slate-50/70 dark:bg-slate-800/40">
                <div>
                  <h3 className="text-lg font-bold">{selectedTask.title}</h3>
                  {selectedTask.description && (
                    <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                      {selectedTask.description}
                    </p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <PriorityBadge priority={selectedTask.priority} />
                  <StatusPill status={selectedTask.status} />
                  <CategoryBadge
                    category={selectedTask.category}
                    overridden={selectedTask.category_overridden}
                    confidence={selectedTask.ml_confidence}
                  />
                </div>

                {selectedTask.deadline && (
                  <p className="text-xs text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                    <CalendarClock className="h-3.5 w-3.5" />
                    Due: {formatDeadline(selectedTask.deadline)}
                  </p>
                )}

                <div className="flex flex-wrap gap-2">
                  {selectedTask.status !== 'completed' && (
                    <Button size="sm" onClick={handleCompleteSelected}>
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Mark Complete
                    </Button>
                  )}
                  <Link to="/tasks">
                    <Button variant="secondary" size="sm">
                      Open in Task Manager <ArrowUpRight className="h-3.5 w-3.5" />
                    </Button>
                  </Link>
                </div>

                <div className="pt-3 border-t border-slate-200 dark:border-slate-700">
                  <p className="text-xs font-semibold flex items-center gap-1.5 mb-2">
                    <Sparkles className="h-3.5 w-3.5 text-violet-500" />
                    Related Tasks (TF-IDF Cosine Similarity)
                  </p>
                  {similar.length > 0 ? (
                    <div className="space-y-1.5">
                      {similar.map((s) => (
                        <div
                          key={s.task.id}
                          className="flex items-center justify-between text-xs rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 px-3 py-2"
                        >
                          <span className="truncate font-medium">{s.task.title}</span>
                          <span className="shrink-0 ml-2 text-violet-600 dark:text-violet-400 font-semibold">
                            {Math.round(s.similarity_score * 100)}%
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-slate-400">No closely related tasks found.</p>
                  )}
                </div>
              </Card>
            ) : (
              <EmptyState
                icon={Sparkles}
                title="Select a suggestion"
                description="Click any match or press Enter to inspect its details and TF-IDF similar tasks."
              />
            )}
          </div>
        </div>
      </Card>
    </div>
  )
}
