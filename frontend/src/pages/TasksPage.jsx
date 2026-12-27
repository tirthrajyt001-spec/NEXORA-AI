import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  CalendarClock,
  CheckCircle2,
  Circle,
  Edit3,
  History,
  Layers,
  List,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Undo2,
  X,
} from 'lucide-react'
import { api } from '../api/client'
import { useToast } from '../context/ToastContext'
import {
  Button,
  Card,
  CategoryBadge,
  EmptyState,
  PriorityBadge,
  Skeleton,
  StatusPill,
} from '../components/ui/Primitives'
import { TaskFormModal } from '../components/tasks/TaskFormModal'
import { CATEGORIES, formatDeadline, formatRelativeDeadline } from '../utils/format'

export function TasksPage() {
  const { pushToast } = useToast()
  const [searchParams, setSearchParams] = useSearchParams()
  const viewMode = searchParams.get('view') === 'priority' ? 'priority' : 'list'

  const [tasks, setTasks] = useState([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  // Filters for List view
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [priorityFilter, setPriorityFilter] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [sortBy, setSortBy] = useState('created_at')

  // Modals & drawers
  const [modalOpen, setModalOpen] = useState(false)
  const [editingTask, setEditingTask] = useState(null)
  const [similarDrawer, setSimilarDrawer] = useState({ open: false, task: null, items: [], loading: false })
  const [undoModal, setUndoModal] = useState({ open: false, items: [], depth: 0, max: 50, loading: false })

  const loadTasks = useCallback(async () => {
    setError('')
    setLoading(true)
    try {
      if (viewMode === 'priority') {
        const res = await api.getPrioritizedTasks(100)
        setTasks(res.items)
        setTotal(res.total_pending)
      } else {
        const res = await api.listTasks({
          search: search.trim() || undefined,
          status: statusFilter || undefined,
          priority: priorityFilter || undefined,
          category: categoryFilter || undefined,
          sort_by: sortBy,
          sort_order: sortBy === 'title' || sortBy === 'deadline' ? 'asc' : 'desc',
          limit: 100,
        })
        setTasks(res.items)
        setTotal(res.total)
      }
    } catch (err) {
      setError(err.message || 'Could not load tasks.')
    } finally {
      setLoading(false)
    }
  }, [viewMode, search, statusFilter, priorityFilter, categoryFilter, sortBy])

  useEffect(() => {
    const timer = window.setTimeout(loadTasks, search ? 200 : 0)
    return () => window.clearTimeout(timer)
  }, [loadTasks, search])

  useEffect(() => {
    const onRefresh = () => loadTasks()
    window.addEventListener('nexora:tasks-updated', onRefresh)
    return () => window.removeEventListener('nexora:tasks-updated', onRefresh)
  }, [loadTasks])

  function switchView(next) {
    setSearchParams(next === 'priority' ? { view: 'priority' } : {})
  }

  async function triggerUndo() {
    try {
      const res = await api.undoLastTaskAction()
      pushToast({ message: `Undid: ${res.description}`, type: 'info' })
      loadTasks()
    } catch (err) {
      pushToast({ message: err.message || 'Nothing to undo.', type: err.status === 404 ? 'info' : 'error' })
    }
  }

  async function handleToggleComplete(task) {
    try {
      if (task.status === 'completed') {
        await api.updateTask(task.id, { status: 'todo' })
        pushToast({ message: `Reopened "${task.title}"`, actionLabel: 'Undo', onAction: triggerUndo })
      } else {
        await api.completeTask(task.id)
        pushToast({ message: `Completed "${task.title}"`, actionLabel: 'Undo', onAction: triggerUndo })
      }
      loadTasks()
    } catch (err) {
      pushToast({ message: err.message || 'Update failed.', type: 'error' })
    }
  }

  async function handleDelete(task) {
    if (!window.confirm(`Delete "${task.title}"? You can undo right after.`)) return
    try {
      await api.deleteTask(task.id)
      pushToast({ message: `Deleted "${task.title}"`, actionLabel: 'Undo', onAction: triggerUndo })
      loadTasks()
    } catch (err) {
      pushToast({ message: err.message || 'Delete failed.', type: 'error' })
    }
  }

  async function openSimilar(task) {
    setSimilarDrawer({ open: true, task, items: [], loading: true })
    try {
      const res = await api.getSimilarTasks(task.id, 5)
      setSimilarDrawer({ open: true, task, items: res.items, loading: false })
    } catch (err) {
      pushToast({ message: err.message || 'Failed to find similar tasks.', type: 'error' })
      setSimilarDrawer({ open: false, task: null, items: [], loading: false })
    }
  }

  async function openUndoHistory() {
    setUndoModal({ open: true, items: [], depth: 0, max: 50, loading: true })
    try {
      const res = await api.getUndoHistory(15)
      setUndoModal({
        open: true,
        items: res.items,
        depth: res.depth,
        max: res.max_size,
        loading: false,
      })
    } catch (err) {
      pushToast({ message: err.message || 'Could not load undo history.', type: 'error' })
      setUndoModal((s) => ({ ...s, open: false, loading: false }))
    }
  }

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Smart Task Manager</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            {viewMode === 'priority'
              ? `${total} pending task(s) ranked by Binary Max-Heap (priority + deadline tie-breaking)`
              : `${total} task(s) in your private workspace`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-1">
            <button
              type="button"
              onClick={() => switchView('list')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                viewMode === 'list'
                  ? 'gradient-brand text-white'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <List className="h-3.5 w-3.5" />
              All Tasks
            </button>
            <button
              type="button"
              onClick={() => switchView('priority')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer ${
                viewMode === 'priority'
                  ? 'gradient-brand text-white'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <Layers className="h-3.5 w-3.5" />
              Heap Queue
            </button>
          </div>

          <Button variant="secondary" size="sm" onClick={openUndoHistory}>
            <History className="h-3.5 w-3.5" />
            Undo Stack
          </Button>
          <Button
            size="sm"
            onClick={() => {
              setEditingTask(null)
              setModalOpen(true)
            }}
          >
            <Plus className="h-3.5 w-3.5" />
            New Task
          </Button>
        </div>
      </div>

      {/* Filters (List view) */}
      {viewMode === 'list' && (
        <Card className="p-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            <div className="relative lg:col-span-2">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter by title, notes, or tag..."
                className="w-full rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 pl-9 pr-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/20"
              />
            </div>

            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            >
              <option value="">All Statuses</option>
              <option value="todo">To Do</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
              <option value="archived">Archived</option>
            </select>

            <select
              aria-label="Filter by priority"
              value={priorityFilter}
              onChange={(e) => setPriorityFilter(e.target.value)}
              className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
            >
              <option value="">All Priorities</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>

            <div className="flex gap-2">
              <select
                aria-label="Filter by category"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                className="flex-1 min-w-0 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-2 text-sm focus:border-blue-500 focus:outline-none"
              >
                <option value="">Category</option>
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
                <option value="General">General</option>
              </select>

              <select
                aria-label="Sort tasks"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="flex-1 min-w-0 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-950 px-2.5 py-2 text-sm focus:border-blue-500 focus:outline-none"
              >
                <option value="created_at">Newest</option>
                <option value="priority_score">Urgency</option>
                <option value="deadline">Deadline</option>
                <option value="title">Title</option>
              </select>
            </div>
          </div>
        </Card>
      )}

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/30 bg-rose-50 dark:bg-rose-950/40 px-4 py-3 text-sm text-rose-700 dark:text-rose-300"
        >
          {error}
        </div>
      )}

      {/* Task List */}
      {loading ? (
        <div className="space-y-3">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      ) : tasks.length === 0 ? (
        <EmptyState
          icon={Sparkles}
          title={viewMode === 'priority' ? 'Priority queue is empty' : 'No matching tasks found'}
          description={
            viewMode === 'priority'
              ? 'All pending tasks are completed! Create a new task to populate the Binary Max-Heap.'
              : 'Create your first task or adjust your filters.'
          }
          action={
            <Button
              size="sm"
              onClick={() => {
                setEditingTask(null)
                setModalOpen(true)
              }}
            >
              <Plus className="h-3.5 w-3.5" />
              Create Task
            </Button>
          }
        />
      ) : (
        <div className="space-y-3">
          {tasks.map((task, idx) => {
            const isDone = task.status === 'completed'
            return (
              <Card
                key={task.id}
                className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center gap-4 hover:border-blue-500/35 transition-all"
              >
                <div className="flex items-start gap-3 flex-1 min-w-0">
                  <button
                    type="button"
                    onClick={() => handleToggleComplete(task)}
                    aria-label={isDone ? `Reopen ${task.title}` : `Complete ${task.title}`}
                    className="mt-0.5 shrink-0 text-slate-400 hover:text-emerald-500 transition-colors cursor-pointer"
                  >
                    {isDone ? (
                      <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                    ) : (
                      <Circle className="h-5 w-5" />
                    )}
                  </button>

                  <div className="min-w-0 flex-1 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {viewMode === 'priority' && (
                        <span className="inline-flex h-5 min-w-5 items-center justify-center rounded-md gradient-brand px-1.5 text-[11px] font-bold text-white">
                          #{idx + 1}
                        </span>
                      )}
                      <h3
                        className={`text-sm sm:text-base font-semibold truncate ${
                          isDone ? 'line-through text-slate-400' : 'text-slate-900 dark:text-white'
                        }`}
                      >
                        {task.title}
                      </h3>
                    </div>

                    {task.description && (
                      <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 line-clamp-2">
                        {task.description}
                      </p>
                    )}

                    <div className="flex flex-wrap items-center gap-2 pt-0.5">
                      <PriorityBadge priority={task.priority} />
                      <StatusPill status={task.status} />
                      <CategoryBadge
                        category={task.category}
                        overridden={task.category_overridden}
                        confidence={task.ml_confidence}
                      />
                      <span className="text-[11px] font-semibold text-violet-600 dark:text-violet-400">
                        Score {task.priority_score}
                      </span>
                      {task.deadline && (
                        <span
                          className={`inline-flex items-center gap-1 text-[11px] ${
                            task.is_overdue
                              ? 'text-rose-600 dark:text-rose-400 font-semibold'
                              : 'text-slate-500 dark:text-slate-400'
                          }`}
                        >
                          <CalendarClock className="h-3 w-3" />
                          {formatDeadline(task.deadline)} ({formatRelativeDeadline(task.deadline)})
                        </span>
                      )}
                      {task.tags?.length > 0 &&
                        task.tags.map((tag) => (
                          <span
                            key={tag}
                            className="rounded-md bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[11px] text-slate-600 dark:text-slate-300"
                          >
                            #{tag}
                          </span>
                        ))}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 sm:self-center shrink-0 pl-8 sm:pl-0">
                  <button
                    type="button"
                    onClick={() => openSimilar(task)}
                    title="Find similar tasks (TF-IDF Cosine Similarity)"
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 px-2.5 py-1.5 text-xs font-medium text-indigo-600 dark:text-indigo-300 hover:bg-indigo-500/10 cursor-pointer"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    <span className="hidden lg:inline">Similar</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setEditingTask(task)
                      setModalOpen(true)
                    }}
                    aria-label={`Edit ${task.title}`}
                    className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-blue-600 hover:bg-blue-500/10 cursor-pointer"
                  >
                    <Edit3 className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(task)}
                    aria-label={`Delete ${task.title}`}
                    className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-rose-600 hover:bg-rose-500/10 cursor-pointer"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </Card>
            )
          })}
        </div>
      )}

      {/* Task Create / Edit Modal */}
      <TaskFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        initialTask={editingTask}
        onSaved={(_saved, isEdit) => {
          pushToast({
            message: isEdit ? 'Task updated!' : 'Task created!',
            actionLabel: 'Undo',
            onAction: triggerUndo,
          })
          loadTasks()
        }}
      />

      {/* Similar Tasks Modal */}
      {similarDrawer.open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
            onClick={() => setSimilarDrawer({ open: false, task: null, items: [], loading: false })}
          />
          <Card className="relative z-10 w-full max-w-md p-6 shadow-2xl animate-fade-in">
            <div className="flex items-start justify-between gap-3 mb-4">
              <div>
                <h2 className="text-base font-bold flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-violet-500" />
                  Similar Tasks
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                  TF-IDF + Cosine Similarity + Top-K Min-Heap for &ldquo;{similarDrawer.task?.title}&rdquo;
                </p>
              </div>
              <button
                type="button"
                aria-label="Close similar tasks"
                onClick={() => setSimilarDrawer({ open: false, task: null, items: [], loading: false })}
                className="p-1 rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {similarDrawer.loading ? (
              <div className="space-y-2">
                <Skeleton className="h-14" />
                <Skeleton className="h-14" />
              </div>
            ) : similarDrawer.items.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400 py-6 text-center">
                No similar tasks found yet in your workspace.
              </p>
            ) : (
              <div className="space-y-2.5 max-h-80 overflow-y-auto">
                {similarDrawer.items.map((rec) => (
                  <div
                    key={rec.task.id}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/40 p-3"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-sm font-semibold truncate">{rec.task.title}</p>
                      <span className="shrink-0 rounded-full bg-violet-500/15 px-2 py-0.5 text-[11px] font-semibold text-violet-600 dark:text-violet-300">
                        {(rec.similarity_score * 100).toFixed(0)}% match
                      </span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                      {rec.task.category} · {rec.task.status.replace('_', ' ')}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
      )}

      {/* Undo Stack Modal */}
      {undoModal.open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
            onClick={() => setUndoModal((s) => ({ ...s, open: false }))}
          />
          <Card className="relative z-10 w-full max-w-md p-6 shadow-2xl animate-fade-in">
            <div className="flex items-start justify-between gap-3 mb-4">
              <div>
                <h2 className="text-base font-bold flex items-center gap-1.5">
                  <History className="h-4 w-4 text-blue-500" />
                  Bounded Undo Stack ({undoModal.depth}/{undoModal.max})
                </h2>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                  LIFO history restoring real SQLite task state
                </p>
              </div>
              <button
                type="button"
                aria-label="Close undo history"
                onClick={() => setUndoModal((s) => ({ ...s, open: false }))}
                className="p-1 rounded-lg text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {undoModal.loading ? (
              <Skeleton className="h-24" />
            ) : undoModal.items.length === 0 ? (
              <p className="text-sm text-slate-500 dark:text-slate-400 py-6 text-center">
                Your Undo Stack is currently empty.
              </p>
            ) : (
              <div className="space-y-2 max-h-72 overflow-y-auto mb-4">
                {undoModal.items.map((item, i) => (
                  <div
                    key={`${item.task_id}-${i}`}
                    className="flex items-center justify-between gap-2 rounded-xl border border-slate-200 dark:border-slate-800 px-3 py-2 text-xs"
                  >
                    <span className="truncate font-medium">{item.description}</span>
                    <span className="shrink-0 uppercase rounded bg-slate-100 dark:bg-slate-800 px-2 py-0.5 text-[10px] font-semibold">
                      {item.action}
                    </span>
                  </div>
                ))}
              </div>
            )}

            <div className="flex justify-end gap-2">
              <Button variant="secondary" size="sm" onClick={() => setUndoModal((s) => ({ ...s, open: false }))}>
                Close
              </Button>
              {undoModal.items.length > 0 && (
                <Button
                  size="sm"
                  onClick={async () => {
                    await triggerUndo()
                    openUndoHistory()
                  }}
                >
                  <Undo2 className="h-3.5 w-3.5" />
                  Pop & Undo Top
                </Button>
              )}
            </div>
          </Card>
        </div>
      )}
    </div>
  )
}
