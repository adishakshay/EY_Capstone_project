/**
 * EDUNEX API client.
 *
 * Single fetch wrapper for the FastAPI backend. The JWT is attached from
 * localStorage on every call; 401 responses clear the session and redirect
 * to /login. The React app NEVER holds Databricks credentials — the backend
 * is the security boundary.
 */

export class ApiError extends Error {
  status: number
  detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === "string" ? detail : `Request failed (${status})`)
    this.status = status
    this.detail = detail
  }

  /** Human-readable message from FastAPI error bodies. */
  messageText(): string {
    if (typeof this.detail === "string") return this.detail
    const d = this.detail as Record<string, unknown> | undefined
    if (d && typeof d.message === "string") return d.message
    if (d && typeof d.detail === "string") return d.detail
    if (Array.isArray(this.detail)) {
      return (this.detail as Array<Record<string, string>>)
        .map((e) => `${(e.loc ?? []).slice(-1)[0] ?? "field"}: ${e.msg ?? "invalid"}`)
        .join("; ")
    }
    return `Request failed (${this.status})`
  }
}

const TOKEN_KEY = "edunex_token"

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (!(init.body instanceof FormData) && init.body) {
    headers.set("Content-Type", "application/json")
  }
  const token = getToken()
  if (token) {
    // Authorization is kept for local dev, but the Databricks Apps reverse
    // proxy strips client-supplied Authorization headers before the request
    // reaches the backend (it injects its own X-Forwarded-* identity headers
    // instead). The app's JWT therefore also travels in a custom header the
    // proxy forwards, and the backend accepts either carrier.
    headers.set("Authorization", `Bearer ${token}`)
    headers.set("X-Edunex-Token", token)
  }

  const response = await fetch(`/api${path}`, { ...init, headers })

  if (response.status === 401 && !path.startsWith("/auth/login")) {
    setToken(null)
    window.location.href = "/login"
    throw new ApiError(401, "Session expired")
  }
  if (!response.ok) {
    let detail: unknown = `HTTP ${response.status}`
    try {
      detail = await response.json()
      if (detail && typeof detail === "object" && "detail" in (detail as object)) {
        detail = (detail as Record<string, unknown>).detail
      }
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(response.status, detail)
  }
  return (await response.json()) as T
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PUT", body: body === undefined ? undefined : JSON.stringify(body) }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, { method: "PATCH", body: body === undefined ? undefined : JSON.stringify(body) }),
  del: <T>(path: string) => request<T>(path, { method: "DELETE" }),
  upload: <T>(path: string, form: FormData) => request<T>(path, { method: "POST", body: form }),
}

// ---- typed endpoint helpers ------------------------------------------------

export interface LoginResponse {
  token: string
  user: SessionUser
}

export interface SessionUser {
  user_id: string
  role: "SUPER_ADMIN" | "ADMIN" | "FACULTY" | "STUDENT"
  student_id: string | null
  faculty_id: string | null
  display_name: string | null
  must_change_password: boolean
  permissions: string[]
}

export const authApi = {
  login: (userId: string, password: string, role?: string) =>
    api.post<LoginResponse>("/auth/login", { user_id: userId, password, role }),
  me: () => api.get<SessionUser>("/auth/me"),
  changePassword: (currentPassword: string, newPassword: string) =>
    api.post<{ status: string; changed: boolean }>("/auth/change-password", {
      current_password: currentPassword,
      new_password: newPassword,
    }),
}

/** Courses relevant to the caller (enrolled / taught / all for admins). */
export const coursesApi = {
  my: () => api.get<{ courses: string[] }>("/my/courses"),
}

/** Course materials: typed-text or uploaded .txt/.md creation + content read. */
export interface MaterialCreateResult extends IngestionResult {
  material_id: string
  file_name: string
  word_count: number
  rag_indexed: boolean
}

export interface MaterialContent {
  material_id: string
  course_id: string
  content: string
  word_count: number
  created_by: string
  created_at: string
}

export const materialsApi = {
  create: (body: {
    course_id: string
    material_title: string
    material_type: string
    subject?: string | null
    topic?: string | null
    chapter?: number | null
    content: string
  }) => api.post<MaterialCreateResult>("/materials", body),
  upload: (form: FormData) => api.upload<MaterialCreateResult>("/materials/upload", form),
  content: (materialId: string) =>
    api.get<MaterialContent>(`/materials/${materialId}/content`),
}

export interface Paginated<T = Record<string, unknown>> {
  rows: T[]
  total: number
  page: number
  page_size: number
  pages: number
}

export interface SeriesPoint {
  label: string
  value: number
}

export interface DashboardSummary {
  summary: Record<string, number | null>
  charts: Record<string, SeriesPoint[]>
}

export interface IngestionResult {
  batch_id: string | null
  dataset: string
  status: string
  rows_total: number
  rows_valid: number
  rows_rejected: number
  errors?: Array<{ row: number; error: string }>
  duplicates?: Array<{ key: string; reason: string }>
  skipped?: Array<{ student_id: string; reason: string }>
  file_path?: string
  job_run_id?: number | null
  message: string
}