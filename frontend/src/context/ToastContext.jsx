import { createContext, useCallback, useContext, useState } from 'react'
import { CheckCircle2, AlertCircle, Info, X, Undo2 } from 'lucide-react'

const ToastContext = createContext(null)

let nextId = 1

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])

  const dismiss = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const pushToast = useCallback(
    ({ message, type = 'success', duration = 4500, actionLabel, onAction }) => {
      const id = nextId++
      setToasts((prev) => [...prev.slice(-3), { id, message, type, actionLabel, onAction }])
      if (duration > 0) {
        window.setTimeout(() => dismiss(id), duration)
      }
      return id
    },
    [dismiss]
  )

  return (
    <ToastContext.Provider value={{ pushToast, dismiss }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-50 flex flex-col gap-2 w-[calc(100vw-2rem)] max-w-sm pointer-events-none"
      >
        {toasts.map((toast) => {
          const Icon =
            toast.type === 'error'
              ? AlertCircle
              : toast.type === 'info'
                ? Info
                : CheckCircle2
          const tone =
            toast.type === 'error'
              ? 'border-red-500/30 bg-red-50 dark:bg-red-950/90 text-red-900 dark:text-red-100'
              : toast.type === 'info'
                ? 'border-blue-500/30 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100'
                : 'border-emerald-500/30 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100'
          const iconTone =
            toast.type === 'error'
              ? 'text-red-500'
              : toast.type === 'info'
                ? 'text-blue-500'
                : 'text-emerald-500'

          return (
            <div
              key={toast.id}
              className={`pointer-events-auto animate-fade-in flex items-center gap-3 rounded-xl border px-4 py-3 shadow-lg backdrop-blur-md ${tone}`}
            >
              <Icon className={`h-4 w-4 shrink-0 ${iconTone}`} />
              <p className="text-sm font-medium flex-1 leading-snug">{toast.message}</p>
              {toast.actionLabel && toast.onAction && (
                <button
                  type="button"
                  onClick={() => {
                    toast.onAction()
                    dismiss(toast.id)
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-blue-700 transition-colors cursor-pointer"
                >
                  <Undo2 className="h-3 w-3" />
                  {toast.actionLabel}
                </button>
              )}
              <button
                type="button"
                aria-label="Dismiss notification"
                onClick={() => dismiss(toast.id)}
                className="text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const ctx = useContext(ToastContext)
  if (!ctx) throw new Error('useToast must be used within ToastProvider')
  return ctx
}
