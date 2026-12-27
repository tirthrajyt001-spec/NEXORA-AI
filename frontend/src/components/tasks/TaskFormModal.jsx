import { useEffect, useState } from 'react'
import { Loader2, Sparkles, X } from 'lucide-react'
import { api } from '../../api/client'
import {
  CATEGORIES,
  fromDateTimeLocalInput,
  toDateTimeLocalInput,
} from '../../utils/format'
import { Button } from '../ui/Primitives'

export function TaskFormModal({ open, onClose, initialTask = null, onSaved }) {
  const isEditing = Boolean(initialTask)

  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState('medium')
  const [status, setStatus] = useState('todo')
  const [category, setCategory] = useState('General')
  const [autoClassify, setAutoClassify] = useState(true)
  const [deadline, setDeadline] = useState('')
  const [estimatedMinutes, setEstimatedMinutes] = useState('')
  const [tagsInput, setTagsInput] = useState('')

  const [prediction, setPrediction] = useState(null)
  const [predicting, setPredicting] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open) return
    setError('')
    setPrediction(null)
    if (initialTask) {
      setTitle(initialTask.title || '')
      setDescription(initialTask.description || '')
      setPriority(initialTask.priority || 'medium')
      setStatus(initialTask.status || 'todo')
      setCategory(initialTask.category || 'General')
      setAutoClassify(false)
      setDeadline(toDateTimeLocalInput(initialTask.deadline))
      setEstimatedMinutes(initialTask.estimated_minutes ? String(initialTask.estimated_minutes) : '')
      setTagsInput((initialTask.tags || []).join(', '))
    } else {
      setTitle('')
      setDescription('')
      setPriority('medium')
      setStatus('todo')
      setCategory('General')
      setAutoClassify(true)
      setDeadline('')
      setEstimatedMinutes('')
      setTagsInput('')
    }
  }, [open, initialTask])

  if (!open) return null

  const parsedTags = tagsInput
    .split(',')
    .map((t) => t.trim())
    .filter(Boolean)

  async function handleSuggestCategory() {
    if (!title.trim()) {
      setError('Enter a task title first so ML can suggest a category.')
      return
    }
    setError('')
    setPredicting(true)
    try {
      const res = await api.predictCategory({
        title: title.trim(),
        description: description.trim() || null,
        tags: parsedTags,
        top_k: 3,
      })
      setPrediction(res)
      if (!res.low_confidence) {
        setCategory(res.category)
      }
      setAutoClassify(false)
    } catch (err) {
      setError(err.message || 'ML classification unavailable.')
    } finally {
      setPredicting(false)
    }
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')

    if (!title.trim()) {
      setError('Task title is required.')
      return
    }

    const estNum = estimatedMinutes ? Number(estimatedMinutes) : null
    if (estNum !== null && (!Number.isInteger(estNum) || estNum < 1 || estNum > 10080)) {
      setError('Estimated minutes must be a whole number between 1 and 10080.')
      return
    }

    const payload = {
      title: title.trim(),
      description: description.trim() || null,
      priority,
      status,
      category: category.trim() || 'General',
      deadline: fromDateTimeLocalInput(deadline),
      estimated_minutes: estNum,
      tags: parsedTags,
    }

    setSubmitting(true)
    try {
      let saved
      if (isEditing) {
        saved = await api.updateTask(initialTask.id, payload)
        // Record human-in-the-loop feedback when correcting an ML-predicted category.
        if (
          initialTask.ml_confidence !== null &&
          payload.category !== initialTask.category &&
          CATEGORIES.includes(payload.category)
        ) {
          await api
            .submitFeedback({
              task_id: initialTask.id,
              corrected_category: payload.category,
              predicted_category: initialTask.category,
            })
            .catch(() => {})
        }
      } else {
        saved = await api.createTask({
          ...payload,
          auto_classify: autoClassify,
        })
      }
      onSaved?.(saved, isEditing)
      onClose()
    } catch (err) {
      const firstErr = err.errors?.[0]?.message
      setError(firstErr || err.message || 'Failed to save task.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="task-modal-title"
        className="relative z-10 w-full max-w-lg max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 p-6 shadow-2xl animate-fade-in"
      >
        <div className="flex items-center justify-between mb-5">
          <h2 id="task-modal-title" className="text-lg font-bold text-slate-900 dark:text-white">
            {isEditing ? 'Edit Task' : 'Create Smart Task'}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-xl border border-rose-500/30 bg-rose-50 dark:bg-rose-950/40 px-3.5 py-2.5 text-sm text-rose-700 dark:text-rose-300"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label htmlFor="task-title" className="block text-sm font-medium mb-1">
              Title <span className="text-rose-500">*</span>
            </label>
            <input
              id="task-title"
              type="text"
              required
              maxLength={200}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. Revise DSA heaps or Kal bijli bill bharna hai"
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3.5 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
            />
          </div>

          <div>
            <label htmlFor="task-desc" className="block text-sm font-medium mb-1">
              Description
            </label>
            <textarea
              id="task-desc"
              rows={2}
              maxLength={4000}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Optional notes, context, or links..."
              className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3.5 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
            />
          </div>

          {/* Live ML Category Prediction */}
          <div className="rounded-xl border border-indigo-500/20 bg-indigo-500/5 p-3.5 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-indigo-700 dark:text-indigo-300">
                <Sparkles className="h-3.5 w-3.5" />
                ML Category Classification
              </div>
              <button
                type="button"
                onClick={handleSuggestCategory}
                disabled={predicting}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700 transition-colors disabled:opacity-50 cursor-pointer"
              >
                {predicting ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <Sparkles className="h-3 w-3" />
                )}
                Suggest Category
              </button>
            </div>

            {!isEditing && (
              <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300 cursor-pointer">
                <input
                  type="checkbox"
                  checked={autoClassify}
                  onChange={(e) => setAutoClassify(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />
                Auto-classify with ML model when saving
              </label>
            )}

            {prediction && (
              <div className="space-y-1.5">
                {prediction.low_confidence ? (
                  <p className="text-xs text-amber-700 dark:text-amber-300 font-medium">
                    Low confidence ({Math.round(prediction.confidence * 100)}% &lt;{' '}
                    {Math.round(prediction.confidence_threshold * 100)}% threshold) — please choose
                    a category manually below.
                  </p>
                ) : (
                  <p className="text-xs text-slate-600 dark:text-slate-300">
                    Predicted:{' '}
                    <strong className="text-indigo-600 dark:text-indigo-300">
                      {prediction.category}
                    </strong>{' '}
                    ({Math.round(prediction.confidence * 100)}% confidence · {prediction.model_name})
                  </p>
                )}
                <div className="flex flex-wrap gap-1.5">
                  {prediction.alternatives.map((alt) => (
                    <button
                      key={alt.category}
                      type="button"
                      onClick={() => {
                        setCategory(alt.category)
                        setAutoClassify(false)
                      }}
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors cursor-pointer ${
                        category === alt.category
                          ? 'border-indigo-500 bg-indigo-600 text-white'
                          : 'border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 hover:border-indigo-400'
                      }`}
                    >
                      {alt.category} · {Math.round(alt.probability * 100)}%
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label htmlFor="task-category" className="block text-sm font-medium mb-1">
                Category
              </label>
              <select
                id="task-category"
                value={category}
                onChange={(e) => {
                  setCategory(e.target.value)
                  setAutoClassify(false)
                }}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
              >
                <option value="General">General</option>
                {CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="task-priority" className="block text-sm font-medium mb-1">
                Priority
              </label>
              <select
                id="task-priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>

            <div>
              <label htmlFor="task-status" className="block text-sm font-medium mb-1">
                Status
              </label>
              <select
                id="task-status"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
              >
                <option value="todo">To Do</option>
                <option value="in_progress">In Progress</option>
                <option value="completed">Completed</option>
                <option value="archived">Archived</option>
              </select>
            </div>

            <div>
              <label htmlFor="task-est" className="block text-sm font-medium mb-1">
                Est. Minutes
              </label>
              <input
                id="task-est"
                type="number"
                min={1}
                max={10080}
                value={estimatedMinutes}
                onChange={(e) => setEstimatedMinutes(e.target.value)}
                placeholder="e.g. 45"
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
            <div>
              <label htmlFor="task-deadline" className="block text-sm font-medium mb-1">
                Deadline
              </label>
              <input
                id="task-deadline"
                type="datetime-local"
                value={deadline}
                onChange={(e) => setDeadline(e.target.value)}
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
              />
            </div>

            <div>
              <label htmlFor="task-tags" className="block text-sm font-medium mb-1">
                Tags (comma separated)
              </label>
              <input
                id="task-tags"
                type="text"
                value={tagsInput}
                onChange={(e) => setTagsInput(e.target.value)}
                placeholder="dsa, exam, urgent"
                className="w-full rounded-xl border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/25"
              />
            </div>
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
            <Button variant="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Saving...
                </>
              ) : isEditing ? (
                'Save Changes'
              ) : (
                'Create Task'
              )}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
