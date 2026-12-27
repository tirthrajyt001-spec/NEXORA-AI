const API_BASE = '/api/v1'
const TOKEN_KEY = 'nexora_access_token'

let onUnauthorizedCallback = null

export function setUnauthorizedHandler(fn) {
  onUnauthorizedCallback = fn
}

export function getStoredToken() {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      localStorage.setItem(TOKEN_KEY, token)
    } else {
      localStorage.removeItem(TOKEN_KEY)
    }
  } catch {
    // ignore storage errors
  }
}

export class ApiError extends Error {
  constructor(message, status, errorCode, errors = []) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.errorCode = errorCode
    this.errors = errors
  }
}

async function request(path, { method = 'GET', body, auth = true, triggerUnauthorized = true } = {}) {
  const headers = {}
  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData
  if (body !== undefined && !isFormData) {
    headers['Content-Type'] = 'application/json'
  }
  if (auth) {
    const token = getStoredToken()
    if (token) {
      headers.Authorization = `Bearer ${token}`
    }
  }

  let response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(
      'Unable to reach the NEXORA AI backend server. Ensure FastAPI is running on port 8000.',
      0,
      'NETWORK_ERROR'
    )
  }

  if (response.status === 204) {
    return null
  }

  let data = null
  const contentType = response.headers.get('content-type') || ''
  if (contentType.includes('application/json')) {
    data = await response.json()
  }

  if (!response.ok) {
    if (response.status === 401 && auth && triggerUnauthorized && onUnauthorizedCallback) {
      onUnauthorizedCallback()
    }
    const detail = data?.detail || `Request failed with status ${response.status}`
    throw new ApiError(detail, response.status, data?.error_code, data?.errors || [])
  }

  return data
}

export const api = {
  // System
  health: () => request('/health', { auth: false }),

  // Auth
  register: (payload) => request('/auth/register', { method: 'POST', body: payload, auth: false }),
  login: (payload) => request('/auth/login', { method: 'POST', body: payload, auth: false }),
  logout: () => request('/auth/logout', { method: 'POST', triggerUnauthorized: false }),
  me: () => request('/auth/me'),

  // Tasks CRUD
  listTasks: (params = {}) => {
    const query = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') query.set(k, String(v))
    })
    const qs = query.toString()
    return request(`/tasks${qs ? `?${qs}` : ''}`)
  },
  getTask: (id) => request(`/tasks/${id}`),
  createTask: (payload) => request('/tasks', { method: 'POST', body: payload }),
  updateTask: (id, payload) => request(`/tasks/${id}`, { method: 'PATCH', body: payload }),
  completeTask: (id) => request(`/tasks/${id}/complete`, { method: 'POST' }),
  deleteTask: (id) => request(`/tasks/${id}`, { method: 'DELETE' }),

  // DSA Endpoints (Heap, Top-K, Trie+DFS, Undo Stack, HashMap)
  getPrioritizedTasks: (limit = 50) => request(`/tasks/prioritized?limit=${limit}`),
  getNextTask: () => request('/tasks/next'),
  getHeapRecommendations: (k = 5) => request(`/tasks/recommendations?k=${k}`),
  getUndoHistory: (limit = 10) => request(`/tasks/undo/history?limit=${limit}`),
  undoLastTaskAction: () => request('/tasks/undo', { method: 'POST' }),
  autocomplete: (q, limit = 10) =>
    request(`/search/autocomplete?q=${encodeURIComponent(q)}&limit=${limit}`),
  getDsaStatus: () => request('/dsa/status'),

  // AI / ML Endpoints
  getMlCategories: () => request('/ml/categories', { auth: false }),
  predictCategory: (payload) => request('/ml/predict', { method: 'POST', body: payload }),
  getMlMetrics: () => request('/ml/metrics'),
  submitFeedback: (payload) => request('/ml/feedback', { method: 'POST', body: payload }),
  listFeedback: () => request('/ml/feedback'),
  getPersonalizedRecommendations: (k = 5) => request(`/ml/recommendations?k=${k}`),
  getSimilarTasks: (taskId, k = 5) => request(`/tasks/${taskId}/similar?k=${k}`),

  // Analytics (Pandas + NumPy) — pass browser UTC offset (e.g. +330 for IST)
  getAnalyticsOverview: (days = 14) => {
    const tzOffset = -new Date().getTimezoneOffset()
    return request(`/analytics/overview?days=${days}&tz_offset_minutes=${tzOffset}`)
  },

  // Document Intelligence (PyPDF + TF-IDF Cosine Similarity + Top-K Min-Heap)
  getDocumentProviders: () => request('/documents/providers', { auth: false }),
  listDocuments: () => request('/documents'),
  uploadDocument: (file) => {
    const formData = new FormData()
    formData.append('file', file)
    return request('/documents/upload', { method: 'POST', body: formData })
  },
  getDocumentChunks: (documentId) => request(`/documents/${documentId}/chunks`),
  deleteDocument: (documentId) => request(`/documents/${documentId}`, { method: 'DELETE' }),
  searchDocuments: (payload) => request('/documents/search', { method: 'POST', body: payload }),
}
