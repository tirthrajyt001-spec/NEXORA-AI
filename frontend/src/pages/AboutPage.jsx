import { useEffect, useState } from 'react'
import { Brain, Cpu, Database, Lock, Rocket, Server, ShieldCheck } from 'lucide-react'
import { api } from '../api/client'
import { Card } from '../components/ui/Primitives'

const DSA_TABLE = [
  { name: 'Binary Max-Heap & Priority Queue', ops: 'peek O(1) · push/pop/update O(log n) · build O(n)', space: 'O(n)', use: 'Task urgency ranking & next-task retrieval' },
  { name: 'Top-K Min-Heap', ops: 'select O(n log k)', space: 'O(k)', use: 'Best task & similarity recommendations' },
  { name: 'Prefix Trie + Iterative DFS', ops: 'insert/delete O(C) · search O(L + m + t log t)', space: 'O(Σ|token|)', use: 'Prefix-based search autocomplete' },
  { name: 'Separate-Chaining HashMap', ops: 'put/get/delete O(1) avg', space: 'O(cap + n)', use: 'Workspace isolation, heap index, metadata lookup' },
  { name: 'Bounded LIFO Stack', ops: 'push/pop/peek O(1)', space: 'O(max_size)', use: 'SQLite-backed Undo rollback (50 ops/user)' },
]

export function AboutPage() {
  const [health, setHealth] = useState(null)
  const [mlMetrics, setMlMetrics] = useState(null)

  useEffect(() => {
    Promise.allSettled([api.health(), api.getMlMetrics()]).then(([h, m]) => {
      if (h.status === 'fulfilled') setHealth(h.value)
      if (m.status === 'fulfilled') setMlMetrics(m.value.report)
    })
  }, [])

  const selected = mlMetrics?.selected_model
  const selStats = selected ? mlMetrics.models?.[selected] : null

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">About NEXORA AI</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-0.5">
          Intelligent Productivity Management System Using AI, Machine Learning, and Data Structures & Algorithms.
        </p>
      </div>

      {/* Live System Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <Card className="p-5 flex items-start gap-3">
          <div className="p-2.5 rounded-xl bg-blue-500/10 text-blue-600 dark:text-blue-400">
            <Server className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Backend API</p>
            <p className="text-sm font-bold mt-0.5">
              {health ? `Online · v${health.version}` : 'Checking...'}
            </p>
            <p className="text-xs text-slate-400">
              SQLite DB: {health?.database_connected ? 'Connected (WAL)' : 'Unavailable'}
            </p>
          </div>
        </Card>

        <Card className="p-5 flex items-start gap-3">
          <div className="p-2.5 rounded-xl bg-violet-500/10 text-violet-600 dark:text-violet-400">
            <Brain className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Active ML Model</p>
            <p className="text-sm font-bold mt-0.5 truncate">
              {selected ? selected.replaceAll('_', ' ') : 'Not loaded'}
            </p>
            <p className="text-xs text-slate-400">
              {selStats
                ? `Holdout Acc ${(selStats.holdout_accuracy * 100).toFixed(1)}% · Macro F1 ${selStats.holdout_f1_macro}`
                : 'Metrics unavailable'}
            </p>
          </div>
        </Card>

        <Card className="p-5 flex items-start gap-3">
          <div className="p-2.5 rounded-xl bg-emerald-500/10 text-emerald-600 dark:text-emerald-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs text-slate-500 dark:text-slate-400">Cost & Privacy</p>
            <p className="text-sm font-bold mt-0.5">₹0 / $0 · Zero Paid APIs</p>
            <p className="text-xs text-slate-400">Local SQLite + Argon2id + JWT</p>
          </div>
        </Card>
      </div>

      {/* Stack */}
      <Card className="p-6">
        <h2 className="text-base font-bold mb-4 flex items-center gap-2">
          <Database className="h-4 w-4 text-blue-500" />
          Technology Stack (100% Free & Open-Source)
        </h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-sm">
          {[
            ['Frontend', 'React 19, Vite 8, Tailwind CSS v4, Lucide, Recharts'],
            ['Backend', 'Python 3.13, FastAPI, Pydantic v2, Uvicorn'],
            ['Database', 'SQLite (WAL mode + FK ON), SQLAlchemy 2.0 ORM'],
            ['Security', 'Argon2id (pwdlib), HS256 JWT (PyJWT), CORS allowlist'],
            ['AI / ML', 'Scikit-learn (TF-IDF, Naive Bayes, Logistic Regression, Cosine Similarity), Joblib'],
            ['Analytics & QA', 'Pandas, NumPy, Pytest (39 passing tests)'],
          ].map(([layer, tech]) => (
            <div
              key={layer}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 p-3.5"
            >
              <p className="text-xs font-semibold text-blue-600 dark:text-blue-400">{layer}</p>
              <p className="mt-1 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">{tech}</p>
            </div>
          ))}
        </div>
      </Card>

      {/* DSA Complexity Table */}
      <Card className="p-6 overflow-x-auto">
        <h2 className="text-base font-bold mb-4 flex items-center gap-2">
          <Cpu className="h-4 w-4 text-violet-500" />
          Implemented DSA Engine & Complexity
        </h2>
        <table className="w-full text-sm border-collapse min-w-[640px]">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-left text-xs text-slate-500 dark:text-slate-400">
              <th className="py-2.5 pr-4 font-semibold">Data Structure</th>
              <th className="py-2.5 pr-4 font-semibold">Time Complexity</th>
              <th className="py-2.5 pr-4 font-semibold">Space</th>
              <th className="py-2.5 font-semibold">Production Usage</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/70 text-xs">
            {DSA_TABLE.map((row) => (
              <tr key={row.name}>
                <td className="py-3 pr-4 font-semibold text-slate-900 dark:text-white">{row.name}</td>
                <td className="py-3 pr-4 font-mono text-indigo-600 dark:text-indigo-300">{row.ops}</td>
                <td className="py-3 pr-4 font-mono">{row.space}</td>
                <td className="py-3 text-slate-600 dark:text-slate-400">{row.use}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>

      {/* Security + Roadmap */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-6 space-y-2.5">
          <h2 className="text-base font-bold flex items-center gap-2">
            <Lock className="h-4 w-4 text-emerald-500" />
            Security & Data Isolation
          </h2>
          <ul className="space-y-2 text-sm text-slate-600 dark:text-slate-400 list-disc pl-5">
            <li>Passwords hashed with salted Argon2id via <code>pwdlib</code>.</li>
            <li>Every SQLAlchemy query strictly scoped by authenticated <code>user_id</code>.</li>
            <li>Cross-user IDOR attempts return <code>404 Not Found</code>.</li>
            <li>Separate in-memory Heap, Trie, HashMap, and Undo Stack per user.</li>
            <li>Cosine similarity vectors computed exclusively over the current user&apos;s tasks.</li>
          </ul>
        </Card>

        <Card className="p-6 space-y-2.5">
          <h2 className="text-base font-bold flex items-center gap-2">
            <Rocket className="h-4 w-4 text-violet-500" />
            Future Upgrade Roadmap (v2)
          </h2>
          <ul className="space-y-2 text-sm text-slate-600 dark:text-slate-400 list-disc pl-5">
            <li>Graph-based DAG task dependencies (cycle detection & topological sort).</li>
            <li>PDF Intelligence: extract syllabus/assignment tasks locally via <code>pypdf</code>.</li>
            <li>Local AI Assistant: RAG over user tasks backed by optional Ollama.</li>
            <li>PostgreSQL + Alembic migrations and Docker Compose deployment.</li>
          </ul>
        </Card>
      </div>
    </div>
  )
}
