import { useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { z } from "zod"
import { ChevronLeft, ChevronRight, GraduationCap, Search, UserPlus } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api, type IngestionResult, type Paginated } from "@/lib/api"
import { SubmissionReceipt } from "@/components/SubmissionReceipt"
import {
  Badge, Button, Card, Input, Label, PageHeader, Select, Spinner,
  Table, TBody, TD, TH, THead, TR,
} from "@/components/ui"

type StudentRow = {
  student_id: string
  full_name: string | null
  email: string | null
  department_name: string | null
  year_of_study: number | null
  student_status: string | null
  city: string | null
}

interface Filters {
  search: string
  department: string
  status: string
  year: string
  page: number
}

const EMPTY: Filters = { search: "", department: "", status: "", year: "", page: 1 }

function listQuery(f: Filters) {
  const params = new URLSearchParams()
  if (f.search) params.set("search", f.search)
  if (f.department) params.set("department", f.department)
  if (f.status) params.set("status", f.status)
  if (f.year) params.set("year", f.year)
  params.set("page", String(f.page))
  params.set("page_size", "25")
  return params.toString()
}

export default function StudentsPage() {
  const { can, user } = useAuth()
  const [filters, setFilters] = useState<Filters>(EMPTY)
  const [showForm, setShowForm] = useState(false)
  const [receipt, setReceipt] = useState<IngestionResult | null>(null)
  const queryClient = useQueryClient()

  const students = useQuery<Paginated<StudentRow>>({
    queryKey: ["students", filters],
    queryFn: () => api.get(`/students?${listQuery(filters)}`),
  })

  const options = useQuery<Record<string, string[]>>({
    queryKey: ["dashboard-filters"],
    queryFn: () => api.get("/dashboard/filters"),
  })

  const registerStudent = useMutation<
    IngestionResult,
    ApiError,
    { payload: Record<string, string>; login?: { user_id: string; password: string } }
  >({
    mutationFn: async ({ payload, login }) => {
      const result = await api.post<IngestionResult>("/students", payload)
      // Provision the platform login right away — user creation is independent
      // of the medallion pipeline (the users table is operational, not gold).
      if (login) {
        try {
          await api.post("/admin/users", {
            user_id: login.user_id,
            password: login.password,
            role: "STUDENT",
            student_id: payload.student_id,
          })
        } catch (err) {
          // Surface login-provisioning failures without losing the batch receipt.
          return {
            ...result,
            message:
              `${result.message ? result.message + " " : ""}` +
              `Note: platform login could not be created — ${
                err instanceof ApiError ? err.messageText() : "unknown error"
              }`,
          }
        }
      }
      return result
    },
    onSuccess: (result) => {
      setReceipt(result)
      setShowForm(false)
      queryClient.invalidateQueries({ queryKey: ["students"] })
    },
    onError: (err) => setReceipt({
      batch_id: null, dataset: "students", status: "Failed",
      rows_total: 1, rows_valid: 0, rows_rejected: 1,
      message: err.messageText(),
    }),
  })

  const pages = students.data?.pages ?? 1

  return (
    <div>
      <PageHeader
        title="Students"
        description={
          user?.role === "STUDENT"
            ? "Your student record"
            : "Registered students (silver layer — cleaned, current records)"
        }
      />

      {/* -------------------------------------------------- registration form */}
      {can("students:write") && !showForm && (
        <Button className="mb-4" onClick={() => { setReceipt(null); setShowForm(true) }}>
          <UserPlus className="h-4 w-4" /> Register new student
        </Button>
      )}

      {showForm && (
        <Card className="mb-6 p-6">
          <RegisterStudentForm
            submitting={registerStudent.isPending}
            onSubmit={(payload, login) => registerStudent.mutate({ payload, login })}
            onCancel={() => setShowForm(false)}
          />
        </Card>
      )}

      {/* ------------------------------------------------------ async receipt */}
      {receipt && (
        <div className="mb-6">
          <SubmissionReceipt receipt={receipt} />
        </div>
      )}

      {/* ------------------------------------------------------------ filters */}
      {user?.role !== "STUDENT" && (
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="flex flex-col gap-1">
            <Label className="text-xs">Search</Label>
            <div className="relative">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
              <Input
                className="w-56 pl-8"
                placeholder="ID, name, email, city…"
                value={filters.search}
                onChange={(e) =>
                  setFilters((f) => ({ ...f, search: e.target.value, page: 1 }))
                }
              />
            </div>
          </div>
          <div className="flex flex-col gap-1">
            <Label className="text-xs">Department</Label>
            <Select
              className="w-44"
              value={filters.department}
              onChange={(e) => setFilters((f) => ({ ...f, department: e.target.value, page: 1 }))}
            >
              <option value="">All departments</option>
              {(options.data?.departments ?? []).map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </Select>
          </div>
          <div className="flex flex-col gap-1">
            <Label className="text-xs">Status</Label>
            <Select
              className="w-36"
              value={filters.status}
              onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value, page: 1 }))}
            >
              <option value="">All</option>
              <option value="Active">Active</option>
              <option value="Inactive">Inactive</option>
              <option value="Graduated">Graduated</option>
            </Select>
          </div>
          <div className="flex flex-col gap-1">
            <Label className="text-xs">Year</Label>
            <Select
              className="w-28"
              value={filters.year}
              onChange={(e) => setFilters((f) => ({ ...f, year: e.target.value, page: 1 }))}
            >
              <option value="">All</option>
              {[1, 2, 3, 4].map((y) => (
                <option key={y} value={y}>{y}</option>
              ))}
            </Select>
          </div>
        </div>
      )}

      {/* -------------------------------------------------------------- table */}
      <Card className="p-4">
        {students.isLoading ? (
          <div className="flex justify-center py-12"><Spinner /></div>
        ) : students.isError ? (
          <p className="py-8 text-center text-sm text-destructive">
            {(students.error as ApiError).messageText()}
          </p>
        ) : (
          <>
            <Table>
              <THead>
                <TR>
                  <TH>Student ID</TH>
                  <TH>Name</TH>
                  <TH>Email</TH>
                  <TH>Department</TH>
                  <TH>Year</TH>
                  <TH>City</TH>
                  <TH>Status</TH>
                  <TH />
                </TR>
              </THead>
              <TBody>
                {students.data?.rows.map((s) => (
                  <TR key={s.student_id}>
                    <TD className="font-mono text-xs">{s.student_id}</TD>
                    <TD>{s.full_name ?? "—"}</TD>
                    <TD className="max-w-[220px] truncate text-muted-foreground">{s.email ?? "—"}</TD>
                    <TD>{s.department_name ?? "—"}</TD>
                    <TD>{s.year_of_study ?? "—"}</TD>
                    <TD>{s.city ?? "—"}</TD>
                    <TD>
                      <Badge variant={s.student_status === "Active" ? "success" : "secondary"}>
                        {s.student_status ?? "—"}
                      </Badge>
                    </TD>
                    <TD>
                      <Link
                        className="text-primary hover:underline"
                        to={`/students/${encodeURIComponent(s.student_id)}`}
                      >
                        View
                      </Link>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            {!students.data?.rows.length && (
              <p className="py-8 text-center text-sm text-muted-foreground">
                No students match the filters. Recent registrations appear here after the
                pipeline completes (see the receipt above).
              </p>
            )}

            {/* pagination */}
            <div className="mt-4 flex items-center justify-between text-sm text-muted-foreground">
              <span>
                {students.data?.total ?? 0} student{(students.data?.total ?? 0) === 1 ? "" : "s"}
              </span>
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={filters.page <= 1}
                  onClick={() => setFilters((f) => ({ ...f, page: f.page - 1 }))}
                >
                  <ChevronLeft className="h-4 w-4" />
                </Button>
                <span>
                  Page {filters.page} of {Math.max(pages, 1)}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={filters.page >= pages}
                  onClick={() => setFilters((f) => ({ ...f, page: f.page + 1 }))}
                >
                  <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>
    </div>
  )
}

/* ========================================================================== */
/* Registration form — mirrors the backend Student model exactly.             */
/* ========================================================================== */

const registerSchema = z.object({
  student_id: z
    .string()
    .min(2).max(20)
    .regex(/^[A-Za-z0-9_-]+$/, "Letters, digits, underscore, hyphen only"),
  first_name: z.string().min(1, "Required").max(100),
  last_name: z.string().min(1, "Required").max(100),
  email: z.string().email("Valid email required"),
  gender: z.string().optional(),
  date_of_birth: z.string().optional(),
  phone_number: z.string().optional(),
  department_name: z.string().min(1, "Required"),
  year_of_study: z.coerce.number().int().min(1).max(8),
  admission_date: z.string().optional(),
  city: z.string().optional(),
  create_login: z.boolean().optional(),
  login_user_id: z.string().optional(),
  login_password: z.string().min(8, "At least 8 characters").optional().or(z.literal("")),
})

type RegisterFormInput = z.input<typeof registerSchema>
type RegisterFormOutput = z.output<typeof registerSchema>

function RegisterStudentForm({
  submitting,
  onSubmit,
  onCancel,
}: {
  submitting: boolean
  onSubmit: (payload: Record<string, string>, login?: { user_id: string; password: string }) => void
  onCancel: () => void
}) {
  const {
    register,
    handleSubmit,
    watch,
    formState: { errors },
  } = useForm<RegisterFormInput, unknown, RegisterFormOutput>({ resolver: zodResolver(registerSchema) })

  const departments = useQuery<Record<string, string[]>>({
    queryKey: ["dashboard-filters"],
    queryFn: () => api.get("/dashboard/filters"),
  })

  // department_id is a required CSV column; derive it from department_name.
  const selectedDeptName = watch("department_name")
  const departmentId = useMemo(() => {
    const name = selectedDeptName ?? ""
    return (
      name.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || ""
    )
  }, [selectedDeptName])

  function submit(values: RegisterFormOutput) {
    // Serialize exactly like the backend CSV schema; optional blanks -> "".
    const payload: Record<string, string> = {
      student_id: values.student_id.trim().toUpperCase(),
      first_name: values.first_name,
      last_name: values.last_name,
      full_name: `${values.first_name} ${values.last_name}`,
      email: values.email,
      gender: values.gender || "",
      date_of_birth: values.date_of_birth || "",
      phone_number: values.phone_number || "",
      department_id: departmentId || values.department_name,
      department_name: values.department_name,
      year_of_study: String(values.year_of_study),
      admission_date: values.admission_date || new Date().toISOString().slice(0, 10),
      student_status: "Active",
      city: values.city || "",
      created_at: new Date().toISOString().slice(0, 19).replace("T", " "),
    }
    const login =
      values.create_login && values.login_user_id && values.login_password
        ? { user_id: values.login_user_id.trim(), password: values.login_password }
        : undefined
    onSubmit(payload, login)
  }

  return (
    <form className="flex flex-col gap-4" onSubmit={handleSubmit(submit)} noValidate>
      <div className="flex items-center gap-2">
        <GraduationCap className="h-5 w-5 text-primary" />
        <h2 className="text-lg font-semibold">Register new student</h2>
      </div>
      <p className="text-sm text-muted-foreground">
        The record is validated, stored as an append-only batch, and processed through
        the existing Bronze → Silver → Gold pipeline. You will receive a submission
        receipt immediately; analytics refresh when processing completes.
      </p>

      <div className="grid gap-4 md:grid-cols-3">
        <Field label="Student ID" error={errors.student_id?.message}>
          <Input placeholder="e.g. STU651" {...register("student_id")} />
        </Field>
        <Field label="First name" error={errors.first_name?.message}>
          <Input placeholder="e.g. Rahul" {...register("first_name")} />
        </Field>
        <Field label="Last name" error={errors.last_name?.message}>
          <Input placeholder="e.g. Kumar" {...register("last_name")} />
        </Field>
        <Field label="Email" error={errors.email?.message}>
          <Input type="email" placeholder="rahul@example.com" {...register("email")} />
        </Field>
        <Field label="Gender" error={errors.gender?.message}>
          <Select {...register("gender")}>
            <option value="">Prefer not to say</option>
            <option>Male</option>
            <option>Female</option>
            <option>Other</option>
          </Select>
        </Field>
        <Field label="Date of birth" error={errors.date_of_birth?.message}>
          <Input type="date" {...register("date_of_birth")} />
        </Field>
        <Field label="Phone number" error={errors.phone_number?.message}>
          <Input placeholder="e.g. 9876543210" {...register("phone_number")} />
        </Field>
        <Field label="Department" error={errors.department_name?.message}>
          <Select {...register("department_name")}>
            <option value="">Select department</option>
            {(departments.data?.departments ?? []).map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </Select>
        </Field>
        <Field label="Year of study" error={errors.year_of_study?.message}>
          <Select {...register("year_of_study")}>
            {[1, 2, 3, 4].map((y) => (
              <option key={y} value={y}>Year {y}</option>
            ))}
          </Select>
        </Field>
        <Field label="Admission date" error={errors.admission_date?.message}>
          <Input type="date" {...register("admission_date")} />
        </Field>
        <Field label="City" error={errors.city?.message}>
          <Input placeholder="e.g. Bengaluru" {...register("city")} />
        </Field>
      </div>

      {/* Optional: provision a platform login linked to this student */}
      <div className="rounded-lg border p-4">
        <label className="flex cursor-pointer items-center gap-2 text-sm">
          <input type="checkbox" className="h-4 w-4" {...register("create_login")} />
          Create a platform login for this student (they can sign in immediately)
        </label>
        {watch("create_login") && (
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <Field label="Login user ID" error={errors.login_user_id?.message}>
              <Input placeholder="e.g. rahul.kumar" autoComplete="off" {...register("login_user_id")} />
            </Field>
            <Field label="Temporary password" error={errors.login_password?.message}>
              <Input type="password" placeholder="min. 8 characters" autoComplete="new-password" {...register("login_password")} />
            </Field>
            <p className="text-xs text-muted-foreground md:col-span-2">
              The login is linked to student ID{" "}
              <span className="font-mono">{(watch("student_id") || "…").toUpperCase()}</span> with the
              STUDENT role, so the student sees only their own records.
            </p>
          </div>
        )}
      </div>

      <div className="flex items-center gap-2">
        <Button type="submit" loading={submitting}>Register student</Button>
        <Button type="button" variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  )
}

function Field({
  label,
  error,
  children,
}: {
  label: string
  error?: string
  children: React.ReactNode
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label className="text-xs">{label}</Label>
      {children}
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  )
}