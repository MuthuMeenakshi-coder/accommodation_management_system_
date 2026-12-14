import type { AuthResponse, User } from './types'

const TOKEN_KEY = 'accommodation_access_token'
const USER_KEY = 'accommodation_user'

let onUnauthorizedCallback: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorizedCallback = handler
}

export function getToken(): string | null { return localStorage.getItem(TOKEN_KEY) }
export function getStoredUser(): User | null {
  const value = localStorage.getItem(USER_KEY)
  if (!value) return null
  try {
    return JSON.parse(value)
  } catch {
    return null
  }
}
export function saveAuth(response: AuthResponse) {
  localStorage.setItem(TOKEN_KEY, response.access_token)
  localStorage.setItem(USER_KEY, JSON.stringify(response.user))
}
export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

function buildQuery(params?: Record<string, string | number | boolean | null | undefined>): string {
  if (!params) return ''
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '') {
      search.set(key, String(value))
    }
  }
  const qs = search.toString()
  return qs ? `?${qs}` : ''
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getToken()
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (options.body) headers.set('Content-Type', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(path, { ...options, headers })
  // 204 No Content and similar have no body — never attempt JSON.parse on them
  const hasBody = response.status !== 204 && response.status !== 205
  const contentType = response.headers.get('content-type')
  const body = hasBody && contentType?.includes('application/json') ? await response.json() : null
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/api/v1/auth/login') && !path.startsWith('/api/v1/auth/register')) {
      clearAuth()
      if (onUnauthorizedCallback) onUnauthorizedCallback()
    }
    let message = 'The request could not be completed.'
    if (typeof body?.detail === 'string') {
      message = body.detail
    } else if (body?.detail?.message) {
      message = body.detail.message
    } else if (Array.isArray(body?.detail) && body.detail.length > 0) {
      message = body.detail.map((err: any) => err?.msg || JSON.stringify(err)).join('; ')
    }
    throw new Error(message)
  }
  return body as T
}

export const authApi = {
  login: (email: string, password: string) => request<AuthResponse>('/api/v1/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (email: string, password: string, full_name: string, employee_code?: string) => request<AuthResponse>('/api/v1/auth/register', { method: 'POST', body: JSON.stringify({ email, password, full_name, employee_code: employee_code || null }) }),
  me: () => request<User>('/api/v1/auth/me'),
}

const list = <T>(path: string) => (params?: Record<string, string | number | boolean | null | undefined>) =>
  request<T[]>(`${path}${buildQuery(params)}`)

export async function listAll<T>(
  fetchPage: (params?: Record<string, string | number | boolean | null | undefined>) => Promise<T[]>,
  params: Record<string, string | number | boolean | null | undefined> = {},
): Promise<T[]> {
  const all: T[] = []
  const pageSize = 100
  for (let skip = 0; ; skip += pageSize) {
    const batch = await fetchPage({ ...params, skip, limit: pageSize })
    all.push(...batch)
    if (batch.length < pageSize) break
  }
  return all
}

export const api = {
  buildings: {
    list: list<any>('/api/v1/buildings'),
    create: (body: any) => request<any>('/api/v1/buildings', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: any) => request<any>(`/api/v1/buildings/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/api/v1/buildings/${id}`, { method: 'DELETE' }),
  },
  floors: {
    list: list<any>('/api/v1/floors'),
    create: (body: any) => request<any>('/api/v1/floors', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: any) => request<any>(`/api/v1/floors/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/api/v1/floors/${id}`, { method: 'DELETE' }),
  },
  rooms: {
    list: list<any>('/api/v1/rooms'),
    create: (body: any) => request<any>('/api/v1/rooms', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: any) => request<any>(`/api/v1/rooms/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/api/v1/rooms/${id}`, { method: 'DELETE' }),
  },
  beds: {
    list: list<any>('/api/v1/beds'),
    available: (params?: Record<string, string | number | boolean | null | undefined>) =>
      request<any[]>(`/api/v1/beds/available${buildQuery(params)}`),
    create: (body: any) => request<any>('/api/v1/beds', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: any) => request<any>(`/api/v1/beds/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/api/v1/beds/${id}`, { method: 'DELETE' }),
  },
  employees: {
    list: list<any>('/api/v1/employees'),
    me: () => request<any>('/api/v1/employees/me'),
    create: (body: any) => request<any>('/api/v1/employees', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: any) => request<any>(`/api/v1/employees/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/api/v1/employees/${id}`, { method: 'DELETE' }),
  },
  allocations: {
    list: list<any>('/api/v1/allocations'),
    create: (body: any) => request<any>('/api/v1/allocations', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: any) => request<any>(`/api/v1/allocations/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    checkIn: (id: string, body: any = {}) => request<any>(`/api/v1/allocations/${id}/check-in`, { method: 'POST', body: JSON.stringify(body) }),
    checkOut: (id: string, body: any = {}) => request<any>(`/api/v1/allocations/${id}/check-out`, { method: 'POST', body: JSON.stringify(body) }),
    transfer: (id: string, body: any) => request<any>(`/api/v1/allocations/${id}/transfer`, { method: 'POST', body: JSON.stringify(body) }),
    cancel: (id: string, body: any) => request<any>(`/api/v1/allocations/${id}/cancel`, { method: 'POST', body: JSON.stringify(body) }),
  },
  maintenance: {
    list: list<any>('/api/v1/maintenance'),
    assignees: () => request<any[]>('/api/v1/maintenance/assignees'),
    create: (body: any) => request<any>('/api/v1/maintenance', { method: 'POST', body: JSON.stringify(body) }),
    assign: (id: string, body: any) => request<any>(`/api/v1/maintenance/${id}/assign`, { method: 'PATCH', body: JSON.stringify(body) }),
    updateStatus: (id: string, body: any) => request<any>(`/api/v1/maintenance/${id}/status`, { method: 'PATCH', body: JSON.stringify(body) }),
  },
  inventory: {
    items: list<any>('/api/v1/inventory'),
    createItem: (body: any) => request<any>('/api/v1/inventory', { method: 'POST', body: JSON.stringify(body) }),
    updateItem: (id: string, body: any) => request<any>(`/api/v1/inventory/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    removeItem: (id: string) => request<void>(`/api/v1/inventory/${id}`, { method: 'DELETE' }),
    handovers: list<any>('/api/v1/inventory/handovers'),
    createHandover: (body: any) => request<any>('/api/v1/inventory/handovers', { method: 'POST', body: JSON.stringify(body) }),
  },
  finance: {
    statements: list<any>('/api/v1/finance/statements'),
    createStatement: (body: any) => request<any>('/api/v1/finance/statements', { method: 'POST', body: JSON.stringify(body) }),
    generate: (id: string) => request<any>(`/api/v1/finance/statements/${id}/generate`, { method: 'PATCH' }),
    pay: (id: string) => request<any>(`/api/v1/finance/statements/${id}/pay`, { method: 'PATCH' }),
    cancel: (id: string) => request<any>(`/api/v1/finance/statements/${id}/cancel`, { method: 'PATCH' }),
  },
  hiringPlans: {
    list: list<any>('/api/v1/hiring-plans'),
    create: (body: any) => request<any>('/api/v1/hiring-plans', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: any) => request<any>(`/api/v1/hiring-plans/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
    remove: (id: string) => request<void>(`/api/v1/hiring-plans/${id}`, { method: 'DELETE' }),
  },
  forecast: (start_date: string, end_date: string) => request<any>(`/api/v1/forecast/occupancy?start_date=${start_date}&end_date=${end_date}`),
  users: {
    list: list<any>('/api/v1/users'),
    create: (body: any) => request<any>('/api/v1/users', { method: 'POST', body: JSON.stringify(body) }),
    update: (id: string, body: any) => request<any>(`/api/v1/users/${id}`, { method: 'PATCH', body: JSON.stringify(body) }),
  },
  dashboard: {
    overview: () => request<any>('/api/v1/dashboard/overview'),
    occupancy: () => request<any>('/api/v1/dashboard/occupancy'),
    upcomingCheckouts: (within_days = 14) => request<any>(`/api/v1/dashboard/upcoming-checkouts?within_days=${within_days}`),
    maintenance: () => request<any>('/api/v1/dashboard/maintenance'),
  },
  ai: {
    recommendBeds: (body: any) => request<any>('/api/v1/ai/recommend-beds', { method: 'POST', body: JSON.stringify(body) }),
    search: (body: any) => request<any>('/api/v1/ai/search', { method: 'POST', body: JSON.stringify(body) }),
  },
  roomQr: {
    list: (base_url?: string) => request<any[]>(`/api/v1/room-qr${buildQuery({ base_url })}`),
    hierarchy: (base_url?: string, building_id?: string) =>
      request<any[]>(`/api/v1/room-qr/hierarchy${buildQuery({ base_url, building_id })}`),
    myRoom: (base_url?: string) =>
      request<any[]>(`/api/v1/room-qr/my-room${buildQuery({ base_url })}`),
    get: (room_id: string, base_url?: string) => request<any>(`/api/v1/room-qr/${room_id}${buildQuery({ base_url })}`),
  },
  bulkImport: {
    downloadTemplate: async () => {
      const token = getToken()
      const res = await fetch('/api/v1/import/residents/template', {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      if (!res.ok) throw new Error('Unable to download template.')
      const blob = await res.blob()
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = 'residents_import_template.xlsx'
      a.click()
      URL.revokeObjectURL(url)
    },
    uploadResidents: async (file: File, dry_run = false) => {
      const token = getToken()
      const formData = new FormData()
      formData.append('file', file)
      const res = await fetch(`/api/v1/import/residents?dry_run=${dry_run}`, {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: formData,
      })
      const body = await res.json().catch(() => null)
      if (!res.ok) {
        if (res.status === 401) {
          clearAuth()
          if (onUnauthorizedCallback) onUnauthorizedCallback()
        }
        throw new Error(body?.detail?.message || body?.detail || 'Bulk import failed.')
      }
      return body
    },
  },
}
