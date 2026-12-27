import { useEffect, useState } from 'react'
import { Brain, BarChart3, Flame, CheckCircle2, AlertTriangle, Clock } from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { api } from '../api/client'
import { useTheme } from '../context/ThemeContext'
import { Card, Skeleton } from '../components/ui/Primitives'
import { formatShortDate } from '../utils/format'

export function AnalyticsPage() {
  const { isDark } = useTheme()
  const [days, setDays] = useState(14)
  const [overview, setOverview] = useState(null)
  const [mlReport, setMlReport] = useState(null)
  const [mlError, setMlError] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setError('')
      try {
        const [ov, ml] = await Promise.allSettled([
          api.getAnalyticsOverview(days),
          api.getMlMetrics(),
        ])
        if (!active) return
        if (ov.status === 'fulfilled') setOverview(ov.value)
        else setError(ov.reason?.message || 'Failed to load analytics.')

        if (ml.status === 'fulfilled') {
          setMlReport(ml.value.report)
          setMlError('')
        } else {
          setMlError(ml.reason?.message || 'ML evaluation metrics unavailable.')
        }
      } finally {
        if (active) setLoading(false)
      }
    }
    load()
    return () => {
      active = false
    }
  }, [days])

  const axisColor = isDark ? '#94a3b8' : '#64748b'
  const gridColor = isDark ? '#1e293b' : '#e2e8f0'
  const tooltipStyle = {
    backgroundColor: isDark ? '#0f172a' : '#ffffff',
    borderColor: isDark ? '#334155' : '#e2e8f0',
    borderRadius: '12px',
    fontSize: '12px',
    color: isDark ? '#f1f5f9' : '#0f172a',
  }

  if (loading && !overview) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-10 w-64" />
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
        <Skeleton className="h-72" />
      </div>
    )
  }

  const summary = overview?.summary
  const trendData = (overview?.daily_trend || []).map((pt) => ({
    ...pt,
    label: formatShortDate(pt.date),
  }))

  const selectedModelKey = mlReport?.selected_model
  const selectedModel = selectedModelKey ? mlReport?.models?.[selectedModelKey] : null
  const modelCompareData = mlReport
    ? Object.entries(mlReport.models || {}).map(([key, m]) => ({
        name: key === 'multinomial_naive_bayes' ? 'Naive Bayes' : 'Logistic Reg.',
        Accuracy: Number((m.holdout_accuracy * 100).toFixed(1)),
        'Macro F1': Number((m.holdout_f1_macro * 100).toFixed(1)),
        'CV F1': Number((m.cv_f1_macro_mean * 100).toFixed(1)),
      }))
    : []

  const cm = selectedModel?.confusion_matrix
  const maxCmVal = cm ? Math.max(1, ...cm.matrix.flat()) : 1

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <BarChart3 className="h-6 w-6 text-blue-500" />
            Productivity Analytics
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            Real server-side Pandas & NumPy aggregations alongside verified ML evaluation metrics.
          </p>
        </div>

        <div className="inline-flex rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 p-1">
          {[7, 14, 30].map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setDays(d)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                days === d
                  ? 'gradient-brand text-white'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {d}d
            </button>
          ))}
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-50 dark:bg-rose-950/40 px-4 py-3 text-sm text-rose-700 dark:text-rose-300">
          {error}
        </div>
      )}

      {/* Summary Stats */}
      {summary && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            { icon: CheckCircle2, label: 'Completion Rate', value: `${summary.completion_rate}%`, tone: 'text-emerald-500' },
            { icon: Flame, label: 'Active Streak', value: `${summary.streak_days} days`, tone: 'text-amber-500' },
            { icon: Clock, label: 'Avg Pending Score', value: summary.avg_priority_score, tone: 'text-violet-500' },
            { icon: AlertTriangle, label: 'Overdue Now', value: summary.overdue_tasks, tone: 'text-rose-500' },
          ].map(({ icon: Icon, label, value, tone }) => (
            <Card key={label} className="p-5">
              <div className="flex items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
                <Icon className={`h-4 w-4 ${tone}`} />
                {label}
              </div>
              <p className="mt-2 text-2xl font-bold">{value}</p>
            </Card>
          ))}
        </div>
      )}

      {/* Trend + Priority Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-6">
          <h2 className="text-sm font-semibold mb-1">Created vs Completed ({days} Days)</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mb-4">
            Aggregated from real `task_events` records
          </p>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="label" tick={{ fill: axisColor, fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fill: axisColor, fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Area type="monotone" dataKey="created" name="Created" stroke="#2563eb" fill="#2563eb" fillOpacity={0.18} />
                <Area type="monotone" dataKey="completed" name="Completed" stroke="#7c3aed" fill="#7c3aed" fillOpacity={0.22} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-6">
          <h2 className="text-sm font-semibold mb-1">Priority Breakdown</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mb-4">
            Pending vs completed tasks across priority levels
          </p>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview?.priority_distribution || []} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="priority" tick={{ fill: axisColor, fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fill: axisColor, fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="pending" name="Pending" stackId="a" fill="#2563eb" radius={[0, 0, 4, 4]} />
                <Bar dataKey="completed" name="Completed" stackId="a" fill="#7c3aed" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Category Breakdown */}
      <Card className="p-6">
        <h2 className="text-sm font-semibold mb-1">Category Workload</h2>
        <p className="text-xs text-slate-500 dark:text-slate-400 mb-4">
          Pending and completed distribution across your categories
        </p>
        {overview?.category_distribution?.length ? (
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={overview.category_distribution} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                <XAxis dataKey="category" tick={{ fill: axisColor, fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fill: axisColor, fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="pending" name="Pending" fill="#3b82f6" radius={[4, 4, 0, 0]} />
                <Bar dataKey="completed" name="Completed" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="py-10 text-center text-sm text-slate-400">
            No tasks available yet to chart category workload.
          </p>
        )}
      </Card>

      {/* Honest ML Model Transparency Panel */}
      <Card className="p-6 space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold flex items-center gap-2">
              <Brain className="h-5 w-5 text-violet-500" />
              ML Model Transparency & Real Evaluation
            </h2>
            {mlReport && (
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
                Selected: <strong>{mlReport.selected_model}</strong> ({mlReport.model_version}) ·{' '}
                {mlReport.dataset.unique_samples} synthetic demo rows · Train/Test overlap:{' '}
                <strong>{mlReport.dataset.train_test_overlap_count}</strong>
              </p>
            )}
          </div>
          {mlReport && (
            <span className="self-start sm:self-auto rounded-full bg-indigo-500/10 border border-indigo-500/20 px-3 py-1 text-[11px] font-medium text-indigo-700 dark:text-indigo-300">
              {mlReport.dataset.source_type}
            </span>
          )}
        </div>

        {mlError ? (
          <p className="text-sm text-amber-600 dark:text-amber-400">{mlError}</p>
        ) : mlReport && selectedModel ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="space-y-4">
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={modelCompareData} margin={{ top: 5, right: 12, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke={gridColor} />
                    <XAxis dataKey="name" tick={{ fill: axisColor, fontSize: 11 }} />
                    <YAxis domain={[0, 100]} unit="%" tick={{ fill: axisColor, fontSize: 11 }} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Accuracy" fill="#2563eb" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="Macro F1" fill="#7c3aed" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="CV F1" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="grid grid-cols-3 gap-2 text-center">
                {Object.entries(selectedModel.per_language_accuracy || {}).map(([lang, info]) => (
                  <div
                    key={lang}
                    className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-800/40 p-2.5"
                  >
                    <p className="text-[11px] uppercase font-semibold text-slate-500 dark:text-slate-400">
                      {lang === 'hi' ? 'Hindi' : lang === 'en' ? 'English' : 'Hinglish'}
                    </p>
                    <p className="text-base font-bold text-slate-900 dark:text-white mt-0.5">
                      {(info.accuracy * 100).toFixed(1)}%
                    </p>
                    <p className="text-[10px] text-slate-400">n={info.samples}</p>
                  </div>
                ))}
              </div>
            </div>

            {/* Confusion Matrix */}
            {cm && (
              <div className="overflow-x-auto">
                <p className="text-xs font-semibold mb-2 text-slate-600 dark:text-slate-300">
                  Holdout Confusion Matrix (Rows: True · Cols: Predicted)
                </p>
                <table className="w-full text-[11px] border-collapse">
                  <thead>
                    <tr>
                      <th className="p-1.5 text-left text-slate-400">True\Pred</th>
                      {cm.labels.map((lbl) => (
                        <th key={lbl} className="p-1.5 font-medium text-slate-500 dark:text-slate-400">
                          {lbl.slice(0, 4)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {cm.matrix.map((row, ri) => (
                      <tr key={cm.labels[ri]}>
                        <td className="p-1.5 font-semibold text-slate-600 dark:text-slate-300">
                          {cm.labels[ri].slice(0, 5)}
                        </td>
                        {row.map((val, ci) => {
                          const intensity = val / maxCmVal
                          const isDiag = ri === ci
                          const bg =
                            val === 0
                              ? 'transparent'
                              : isDiag
                                ? `rgba(124, 58, 237, ${0.18 + intensity * 0.65})`
                                : `rgba(244, 63, 94, ${0.12 + intensity * 0.45})`
                          return (
                            <td
                              key={ci}
                              className="p-1.5 text-center rounded font-semibold border border-slate-100 dark:border-slate-800/80"
                              style={{ backgroundColor: bg }}
                            >
                              {val}
                            </td>
                          )
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-2 text-[11px] text-slate-400 leading-relaxed">
                  {mlReport.dataset.provenance_note}
                </p>
              </div>
            )}
          </div>
        ) : null}
      </Card>
    </div>
  )
}
