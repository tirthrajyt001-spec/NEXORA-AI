export const CATEGORIES = ['Education', 'Career', 'Work', 'Personal', 'Health', 'Finance']

export const PRIORITY_META = {
  critical: {
    label: 'Critical',
    className:
      'bg-rose-500/12 text-rose-700 dark:text-rose-300 border-rose-500/25',
    dot: 'bg-rose-500',
  },
  high: {
    label: 'High',
    className:
      'bg-amber-500/12 text-amber-700 dark:text-amber-300 border-amber-500/25',
    dot: 'bg-amber-500',
  },
  medium: {
    label: 'Medium',
    className:
      'bg-blue-500/12 text-blue-700 dark:text-blue-300 border-blue-500/25',
    dot: 'bg-blue-500',
  },
  low: {
    label: 'Low',
    className:
      'bg-slate-500/12 text-slate-600 dark:text-slate-300 border-slate-500/25',
    dot: 'bg-slate-400',
  },
}

export const STATUS_META = {
  todo: {
    label: 'To Do',
    className:
      'bg-slate-500/12 text-slate-700 dark:text-slate-300 border-slate-500/20',
  },
  in_progress: {
    label: 'In Progress',
    className:
      'bg-violet-500/12 text-violet-700 dark:text-violet-300 border-violet-500/25',
  },
  completed: {
    label: 'Completed',
    className:
      'bg-emerald-500/12 text-emerald-700 dark:text-emerald-300 border-emerald-500/25',
  },
  archived: {
    label: 'Archived',
    className:
      'bg-zinc-500/12 text-zinc-600 dark:text-zinc-400 border-zinc-500/20',
  },
}

export const CHART_COLORS = [
  '#2563eb',
  '#7c3aed',
  '#0ea5e9',
  '#10b981',
  '#f59e0b',
  '#ec4899',
  '#6366f1',
]

export function formatDeadline(iso) {
  if (!iso) return 'No deadline'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return 'Invalid date'
  return date.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function formatRelativeDeadline(iso) {
  if (!iso) return 'No deadline'
  const diffMs = new Date(iso).getTime() - Date.now()
  const absHours = Math.abs(diffMs) / 3600000
  if (absHours < 1) {
    const mins = Math.max(1, Math.round(Math.abs(diffMs) / 60000))
    return diffMs < 0 ? `${mins}m overdue` : `in ${mins}m`
  }
  if (absHours < 48) {
    const hrs = Math.round(absHours)
    return diffMs < 0 ? `${hrs}h overdue` : `in ${hrs}h`
  }
  const days = Math.round(absHours / 24)
  return diffMs < 0 ? `${days}d overdue` : `in ${days}d`
}

export function toDateTimeLocalInput(iso) {
  if (!iso) return ''
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`
}

export function fromDateTimeLocalInput(value) {
  if (!value) return null
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date.toISOString()
}

export function formatShortDate(isoDate) {
  const date = new Date(`${isoDate}T00:00:00`)
  if (Number.isNaN(date.getTime())) return isoDate
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
