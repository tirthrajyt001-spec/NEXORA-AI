import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowRight,
  BarChart3,
  Brain,
  CheckCircle2,
  Cpu,
  Lock,
  Moon,
  Search,
  Sparkles,
  Sun,
  Undo2,
} from 'lucide-react'
import { api } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { BrandLogo } from '../components/layout/AppShell'
import { Button } from '../components/ui/Primitives'

const FEATURES = [
  {
    icon: Brain,
    title: 'Multilingual ML Classifier',
    description:
      'TF-IDF + Naive Bayes pipeline trained on English, Hindi (Devanagari), and Hinglish tasks with user feedback corrections.',
    accent: 'from-blue-500 to-indigo-500',
  },
  {
    icon: Cpu,
    title: 'Binary Max-Heap & Top-K Queue',
    description:
      'From-scratch heap ranks pending work by urgency and deadline with deterministic tie-breaking and O(1) next-task peek.',
    accent: 'from-violet-500 to-purple-500',
  },
  {
    icon: Search,
    title: 'Trie + DFS Autocomplete',
    description:
      'Per-user prefix Trie traversed with iterative DFS and enriched via HashMap lookup for fast, isolated task search.',
    accent: 'from-sky-500 to-blue-600',
  },
  {
    icon: BarChart3,
    title: 'Pandas & Recharts Analytics',
    description:
      'Real completion trends, overdue alerts, streak tracking, and transparent ML evaluation metrics directly from SQLite.',
    accent: 'from-indigo-500 to-violet-600',
  },
  {
    icon: Undo2,
    title: 'Stack-Based Undo Rollback',
    description:
      'Bounded LIFO stack reverts create, edit, complete, and delete operations directly inside the database.',
    accent: 'from-blue-600 to-violet-600',
  },
  {
    icon: Lock,
    title: 'Isolated & Zero-Cost Stack',
    description:
      'Argon2id hashing, HS256 JWT auth, and strict per-user data/DSA isolation. 100% free and open-source — zero paid APIs.',
    accent: 'from-purple-500 to-indigo-600',
  },
]

export function LandingPage() {
  const { isAuthenticated } = useAuth()
  const { isDark, toggleTheme } = useTheme()
  const [status, setStatus] = useState({ health: null, categories: null })

  useEffect(() => {
    let active = true
    Promise.allSettled([api.health(), api.getMlCategories()]).then(([h, c]) => {
      if (!active) return
      setStatus({
        health: h.status === 'fulfilled' ? h.value : null,
        categories: c.status === 'fulfilled' ? c.value : null,
      })
    })
    return () => {
      active = false
    }
  }, [])

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-[#090d16] text-slate-900 dark:text-slate-100">
      {/* Navbar */}
      <header className="sticky top-0 z-30 border-b border-slate-200/70 dark:border-slate-800/80 bg-white/80 dark:bg-slate-950/80 backdrop-blur-md">
        <div className="max-w-7xl mx-auto h-16 px-4 sm:px-6 flex items-center justify-between gap-4">
          <Link to="/" aria-label="NEXORA AI">
            <BrandLogo />
          </Link>
          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle color theme"
              className="p-2 rounded-xl border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors cursor-pointer"
            >
              {isDark ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
            </button>
            {isAuthenticated ? (
              <Link to="/dashboard">
                <Button size="sm">
                  Open Dashboard <ArrowRight className="h-3.5 w-3.5" />
                </Button>
              </Link>
            ) : (
              <>
                <Link to="/login">
                  <Button variant="ghost" size="sm">
                    Sign In
                  </Button>
                </Link>
                <Link to="/register">
                  <Button size="sm">
                    Get Started <ArrowRight className="h-3.5 w-3.5" />
                  </Button>
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden">
        <div className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 h-96 w-[720px] rounded-full bg-gradient-to-r from-blue-500/20 via-indigo-500/20 to-purple-500/20 blur-3xl" />
        <div className="relative max-w-5xl mx-auto px-4 sm:px-6 pt-16 sm:pt-24 pb-16 text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-blue-500/25 bg-blue-500/10 px-3.5 py-1 text-xs font-medium text-blue-700 dark:text-blue-300 mb-6">
            <Sparkles className="h-3.5 w-3.5" />
            <span>Zero-Budget · Open-Source · Genuine AI/ML & DSA</span>
          </div>

          <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight leading-[1.1]">
            Intelligent Productivity,{' '}
            <span className="gradient-brand-text">Engineered from First Principles</span>
          </h1>

          <p className="mt-5 max-w-2xl mx-auto text-base sm:text-lg text-slate-600 dark:text-slate-400 leading-relaxed">
            NEXORA AI combines multilingual task classification, custom Binary Max-Heap
            prioritization, Trie + DFS autocomplete, Stack-based undo, and Pandas analytics in one
            modern, privacy-isolated workspace.
          </p>

          <div className="mt-8 flex flex-col sm:flex-row items-center justify-center gap-3">
            <Link to={isAuthenticated ? '/dashboard' : '/register'} className="w-full sm:w-auto">
              <Button size="lg" className="w-full sm:w-auto">
                {isAuthenticated ? 'Go to Dashboard' : 'Create Free Account'}
                <ArrowRight className="h-4 w-4" />
              </Button>
            </Link>
            <Link to={isAuthenticated ? '/about' : '/login'} className="w-full sm:w-auto">
              <Button variant="secondary" size="lg" className="w-full sm:w-auto">
                {isAuthenticated ? 'Explore Architecture' : 'Sign In'}
              </Button>
            </Link>
          </div>

          {/* Live backend verification pills (real API responses, never faked) */}
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3 text-xs">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 px-3 py-1 text-slate-600 dark:text-slate-300">
              <span
                className={`h-2 w-2 rounded-full ${
                  status.health?.database_connected ? 'bg-emerald-500' : 'bg-amber-500'
                }`}
              />
              {status.health?.database_connected
                ? `Backend API v${status.health.version} Connected`
                : 'Connecting to backend...'}
            </span>
            {status.categories && (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 dark:border-slate-800 bg-white/80 dark:bg-slate-900/80 px-3 py-1 text-slate-600 dark:text-slate-300">
                <CheckCircle2
                  className={`h-3.5 w-3.5 ${
                    status.categories.model_available ? 'text-violet-500' : 'text-amber-500'
                  }`}
                />
                {status.categories.model_available
                  ? `ML Classifier Ready (${status.categories.categories.length} Categories)`
                  : 'ML Model Not Trained'}
              </span>
            )}
          </div>
        </div>
      </section>

      {/* Feature Grid */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 pb-20">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {FEATURES.map(({ icon: Icon, title, description, accent }) => (
            <div
              key={title}
              className="group rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900/80 p-6 transition-all hover:border-blue-500/40 hover:shadow-md"
            >
              <div
                className={`mb-4 flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br ${accent} text-white shadow-sm`}
              >
                <Icon className="h-5 w-5" />
              </div>
              <h2 className="text-base font-semibold text-slate-900 dark:text-white">{title}</h2>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
                {description}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200/70 dark:border-slate-800 py-8 text-center text-xs text-slate-500 dark:text-slate-400">
        NEXORA AI — Intelligent Productivity Management System · React · FastAPI · SQLite ·
        Scikit-learn · Custom DSA
      </footer>
    </div>
  )
}
