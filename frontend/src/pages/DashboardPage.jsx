import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Clock,
  Flame,
  ListTodo,
  Plus,
  Sparkles,
  TrendingUp,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { useToast } from '../context/ToastContext'
import {
  Button,
  Card,
  CategoryBadge,
  EmptyState,
  PriorityBadge,
  Skeleton,
} from '../components/ui/Primitives'
import { TaskFormModal } from '../components/tasks/TaskFormModal'
import {
  CHART_COLORS,
  formatDeadline,
  formatRelativeDeadline,
  formatShortDate,
} from '../utils/format'

export function DashboardPage() {
  const { user } = useAuth()
  const { isDark } = useTheme()
  const { pushToast } = useToast()

  const [overview, setOverview] = useState(null)
  const [nextTaskRes, setNextTaskRes] = useState(null)
  const [recsRes, setRecsRes] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false)

  const loadDashboard = useCallback(async () => {
    setError('')
    try {
      const [ov, nxt, recs] = await Promise.all([
        api.getAnalyticsOverview(14),
        api.getNextTask(),
        api.getPersonalizedRecommendations(3),
      ])
      setOverview(ov)
      setNextTaskRes(nxt)
      setRecsRes(recs)
    } catch (err) {
      setError(err.message || 'Failed to load dashboard data.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadDashboard()
    const onRefresh = () => loadDashboard()
    window.addEventListener('nexora:tasks-updated', onRefresh)
    return () => window.removeEventListener('nexora:tasks-updated', onRefresh)
  }, [loadDashboard])

  async function handleCompleteNext(task) {
    try {
      await api.completeTask(task.id)
      pushToast({
        message: `Completed "${task.title}"`,
        actionLabel: 'Undo',
        onAction: async () => {
          try {
            await api.undoLastTaskAction()
            loadDashboard()
          } catch (e) {
            pushToast({ message: e.message, type: 'error' })
          }
        },
      })
      loadDashboard()
    } catch (err) {
      pushToast({ message: err.message || 'Could not complete task.', type: 'error' })
    }
  }

  const axisColor = isDark ? '#94a3b8' : '#64748b'
  const gridColor = isDark ? '#1e293b' : '#e2e8f0'
  const tooltipStyle = {
    backgroundColor: isDark ? '#0f172a' : '#ffffff',
    borderColor: isDark ? '#334155' : '#e2e8f0',
    borderRadius: '12px',
    fontSize: '12px',
    color: isDark ? '#f1f5f9' : '#0f172a',
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-10 w-64" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((n) => (
            <Skeleton key={n} className="h-28" />
          ))}
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <Skeleton className="h-72 lg:col-span-2" />
          <Skeleton className="h-72" />
        </div>
      </div>
    )
  }

  const summary = overview?.summary || {
    total_tasks: 0,
    pending_tasks: 0,
    completed_tasks: 0,
    overdue_tasks: 0,
    completion_rate: 0,
    streak_days: 0,
    total_estimated_minutes_pending: 0,
  }
  const nextTask = nextTaskRes?.task || null
  const upcoming = overview?.upcoming_deadlines || []
  const categoryData = overview?.category_distribution || []
  const trendData = (overview?.daily_trend || []).map((pt) => ({
    ...pt,
    label: formatShortDate(pt.date),
  }))

  const kpis = [
    {
      label: 'Total Tasks',
      value: summary.total_tasks,
      icon: ListTodo,
      accent: 'text-blue-600 dark:text-blue-400 bg-blue-500/10',
    },
    {
      label: 'Pending Tasks',
      value: summary.pending_tasks,
      icon: Clock,
      accent: 'text-violet-600 dark:text-violet-400 bg-violet-500/10',
    },
    {
      label: 'Completed Tasks',
      value: summary.completed_tasks,
      icon: CheckCircle2,
      accent: 'text-emerald-600 dark:text-emerald-400 bg-emerald-500/10',
    },
    {
      label: 'Overdue Tasks',
      value: summary.overdue_tasks,
      icon: AlertTriangle,
      accent:
        summary.overdue_tasks > 0
          ? 'text-rose-600 dark:text-rose-400 bg-rose-500/12'
          : 'text-slate-500 bg-slate-500/10',
    },
  ]

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            Welcome back, {user?.full_name?.split(' ')[0]}
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            Live overview powered by SQLite, Binary Max-Heap, and Pandas analytics.
          </p>
        </div>
        <Button onClick={() => setModalOpen(true)}>
          <Plus className="h-4 w-4" />
          New Smart Task
        </Button>
      </div>

      {error && (
        <div
          role="alert"
          className="rounded-xl border border-rose-500/30 bg-rose-50 dark:bg-rose-950/40 px-4 py-3 text-sm text-rose-700 dark:text-rose-300 flex items-center justify-between"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={loadDashboard}
            className="text-xs font-semibold underline cursor-pointer"
          >
            Retry
          </button>
        </div>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map(({ label, value, icon: Icon, accent }) => (
          <Card key={label} className="p-5 flex items-start justify-between gap-3">
            <div>
              <p className="text-xs font-medium text-slate-500 dark:text-slate-400">{label}</p>
              <p className="mt-2 text-3xl font-bold tracking-tight">{value}</p>
            </div>
            <div className={`p-2.5 rounded-xl ${accent}`}>
              <Icon className="h-5 w-5" />
            </div>
          </Card>
        ))}
      </div>

      {/* Recommended Next Task (BinaryMaxHeap.peek) + Productivity Progress */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card className="lg:col-span-2 p-6 relative overflow-hidden">
          <div className="pointer-events-none absolute -right-12 -top-12 h-40 w-40 rounded-full bg-gradient-to-br from-blue-500/15 to-purple-500/15 blur-2xl" />
          <div className="relative">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
              <div className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-blue-600 dark:text-blue-400">
                <Sparkles className="h-3.5 w-3.5" />
                Recommended Next Task · BinaryMaxHeap.peek() O(1)
              </div>
              <Link
                to="/tasks?view=priority"
                className="text-xs font-medium text-slate-500 hover:text-blue-600 dark:hover:text-blue-400 inline-flex items-center gap-1"
              >
                Full Queue <ArrowRight className="h-3 w-3" />
              </Link>
            </div>

            {nextTask ? (
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                <div className="space-y-2 min-w-0">
                  <h2 className="text-xl font-bold text-slate-900 dark:text-white truncate">
                    {nextTask.title}
                  </h2>
                  {nextTask.description && (
                    <p className="text-sm text-slate-600 dark:text-slate-400 line-clamp-2">
                      {nextTask.description}
                    </p>
                  )}
                  <div className="flex flex-wrap items-center gap-2 pt-1">
                    <PriorityBadge priority={nextTask.priority} />
                    <CategoryBadge
                      category={nextTask.category}
                      overridden={nextTask.category_overridden}
                      confidence={nextTask.ml_confidence}
                    />
                    <span className="text-xs font-semibold text-violet-600 dark:text-violet-400">
                      Urgency Score: {nextTask.priority_score}
                    </span>
                    {nextTask.deadline && (
                      <span
                        className={`text-xs inline-flex items-center gap-1 ${
                          nextTask.is_overdue
                            ? 'text-rose-600 dark:text-rose-400 font-semibold'
                            : 'text-slate-500 dark:text-slate-400'
                        }`}
                      >
                        <CalendarClock className="h-3.5 w-3.5" />
                        {formatRelativeDeadline(nextTask.deadline)}
                      </span>
                    )}
                  </div>
                </div>
                <Button onClick={() => handleCompleteNext(nextTask)} className="shrink-0">
                  <CheckCircle2 className="h-4 w-4" />
                  Mark Complete
                </Button>
              </div>
            ) : (
              <EmptyState
                icon={CheckCircle2}
                title="No pending tasks right now"
                description="Create a task to let the ML classifier and Binary Max-Heap rank your next best move."
                action={
                  <Button size="sm" onClick={() => setModalOpen(true)}>
                    <Plus className="h-3.5 w-3.5" />
                    Add Your First Task
                  </Button>
                }
              />
            )}
          </div>
        </Card>

        {/* Productivity Progress */}
        <Card className="p-6 flex flex-col justify-between gap-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Productivity Progress</h2>
            <TrendingUp className="h-4 w-4 text-violet-500" />
          </div>

          <div className="space-y-3">
            <div className="flex items-baseline justify-between">
              <span className="text-3xl font-bold gradient-brand-text">
                {summary.completion_rate}%
              </span>
              <span className="text-xs text-slate-500 dark:text-slate-400">
                {summary.completed_tasks} of {Math.max(0, summary.total_tasks - summary.archived_tasks)} active
              </span>
            </div>
            <div className="h-3 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
              <div
                className="h-full gradient-brand rounded-full transition-all duration-500"
                style={{ width: `${Math.min(100, summary.completion_rate)}%` }}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 pt-2 border-t border-slate-100 dark:border-slate-800">
            <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3">
              <div className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                <Flame className="h-3.5 w-3.5 text-amber-500" />
                Streak
              </div>
              <p className="mt-1 text-lg font-bold">{summary.streak_days}d</p>
            </div>
            <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3">
              <div className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
                <Clock className="h-3.5 w-3.5 text-blue-500" />
                Pending Effort
              </div>
              <p className="mt-1 text-lg font-bold">
                {summary.total_estimated_minutes_pending >= 60
                  ? `${(summary.total_estimated_minutes_pending / 60).toFixed(1)}h`
                  : `${summary.total_estimated_minutes_pending}m`}
              </p>
            </div>
          </div>
        </Card>
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <Card className="lg:col-span-2 p-6">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold">14-Day Activity Trend</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Tasks created vs completed from SQLite event logs
              </p>
            </div>
            <Link
              to="/analytics"
              className="text-xs font-medium text-blue-600 dark:text-blue-400 hover:underline"
            >
              Deep Dive
            </Link>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
                <defs>
                  <linearGradient id="gradCreated" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#2563eb" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#2563eb" stopOpacity={0.02} />
                  </linearGradient>
                  <linearGradient id="gradCompleted" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#7c3aed" stopOpacity={0.32} />
                    <stop offset="95%" stopColor="#7c3aed" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="label" tick={{ fill: axisColor, fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fill: axisColor, fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Area
                  type="monotone"
                  dataKey="created"
                  name="Created"
                  stroke="#2563eb"
                  strokeWidth={2}
                  fill="url(#gradCreated)"
                />
                <Area
                  type="monotone"
                  dataKey="completed"
                  name="Completed"
                  stroke="#7c3aed"
                  strokeWidth={2}
                  fill="url(#gradCompleted)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-6 flex flex-col">
          <h2 className="text-sm font-semibold">Category Distribution</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mb-3">
            Across your saved tasks
          </p>
          {categoryData.length > 0 ? (
            <>
              <div className="h-48 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={categoryData}
                      dataKey="total"
                      nameKey="category"
                      innerRadius={48}
                      outerRadius={76}
                      paddingAngle={3}
                    >
                      {categoryData.map((entry, idx) => (
                        <Cell
                          key={entry.category}
                          fill={CHART_COLORS[idx % CHART_COLORS.length]}
                        />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={tooltipStyle} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-2 space-y-1.5">
                {categoryData.slice(0, 5).map((item, idx) => (
                  <div key={item.category} className="flex items-center justify-between text-xs">
                    <span className="inline-flex items-center gap-2 text-slate-600 dark:text-slate-300">
                      <span
                        className="h-2.5 w-2.5 rounded-full"
                        style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }}
                      />
                      {item.category}
                    </span>
                    <span className="font-semibold">{item.total}</span>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <div className="flex-1 flex items-center justify-center text-xs text-slate-400">
              Add tasks to view category distribution.
            </div>
          )}
        </Card>
      </div>

      {/* Upcoming Deadlines + Personalized Top-K Picks */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold flex items-center gap-2">
              <CalendarClock className="h-4 w-4 text-blue-500" />
              Upcoming Deadlines
            </h2>
            <Link to="/tasks" className="text-xs font-medium text-blue-600 dark:text-blue-400 hover:underline">
              View All
            </Link>
          </div>

          {upcoming.length > 0 ? (
            <div className="space-y-2.5">
              {upcoming.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 px-3.5 py-2.5"
                >
                  <div className="min-w-0">
                    <p className="text-sm font-medium truncate">{item.title}</p>
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {item.category} · {formatDeadline(item.deadline)}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      item.is_overdue
                        ? 'bg-rose-500/15 text-rose-600 dark:text-rose-300'
                        : 'bg-blue-500/10 text-blue-600 dark:text-blue-300'
                    }`}
                  >
                    {formatRelativeDeadline(item.deadline)}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-slate-400 py-6 text-center">
              No pending tasks with deadlines.
            </p>
          )}
        </Card>

        <Card className="p-6">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-semibold flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-violet-500" />
              Top-K Personalized Picks
            </h2>
            <span className="text-[11px] font-medium text-slate-400">
              {recsRes?.strategy === 'tfidf_cosine_plus_heuristic_urgency_topk_heap'
                ? 'TF-IDF + Cosine + Heap'
                : 'Heuristic Urgency Cold Start'}
            </span>
          </div>

          {recsRes?.items?.length > 0 ? (
            <div className="space-y-2.5">
              {recsRes.items.map((rec) => (
                <div
                  key={rec.task.id}
                  className="rounded-xl border border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 px-3.5 py-2.5"
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-medium truncate">
                      <span className="text-violet-600 dark:text-violet-400 font-bold mr-1.5">
                        #{rec.rank}
                      </span>
                      {rec.task.title}
                    </p>
                    <PriorityBadge priority={rec.task.priority} />
                  </div>
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">{rec.reason}</p>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-slate-400 py-6 text-center">
              Add pending tasks to generate Top-K recommendations.
            </p>
          )}
        </Card>
      </div>

      <TaskFormModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        onSaved={() => {
          pushToast({ message: 'Task created successfully!' })
          loadDashboard()
        }}
      />
    </div>
  )
}
