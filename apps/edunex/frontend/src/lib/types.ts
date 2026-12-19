/** Shared frontend types mirroring the FastAPI schemas. */

export type Role = "SUPER_ADMIN" | "ADMIN" | "FACULTY" | "STUDENT"

export interface AuditEntry {
  user_id: string
  role: string
  action: string
  resource: string
  allowed: boolean
  detail: string
  created_at: string
}

export interface ManagedUser {
  user_id: string
  role: Role
  student_id: string | null
  faculty_id: string | null
  display_name: string | null
  is_active: boolean
  created_at: string
  has_password: boolean
}

export interface IngestionBatch {
  batch_id: string
  dataset: string
  source: string
  status: string
  rows_total: number | null
  rows_valid: number | null
  rows_rejected: number | null
  error_detail: string | null
  file_path: string | null
  job_run_id: number | null
  created_by: string
  created_at: string
  updated_at: string
}

export interface PipelineRun {
  run_id: number
  state: string
  result_state: string | null
  start_time: string | null
  duration_ms: number | null
  triggered_by: string
}

export const DATASETS = [
  "students", "courses", "faculty", "enrollments", "attendance", "exams",
  "exam_results", "assignments", "assignment_submissions", "lms_activity",
  "course_materials_metadata", "academic_calendar",
] as const

export type DatasetName = (typeof DATASETS)[number]