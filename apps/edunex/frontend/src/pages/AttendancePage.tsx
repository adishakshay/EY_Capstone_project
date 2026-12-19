import { useMemo, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { CalendarCheck, ClipboardCheck, Search } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api, coursesApi, type IngestionResult, type Paginated } from "@/lib/api"
import { SubmissionReceipt } from "@/components/SubmissionReceipt"
import {
  Badge, Button, Card, Input, Label, PageHeader, Select, Spinner,
  Table, TBody, TD, TH, THead, TR,
} from "@/components/ui"

type Enrollment = { student_id: string; student_name: string | null; enrollment_status: string | null }
type AttendanceRow = {
  attendance_id: string
  student_id: string
  student_name: string | null
  course_id: string
  course_name: string | null
  class_date: string
  attendance_status: string
  attendance_percentage: number | null
  semester: string | null
}

interface BulkPayload {
  course_id: string
  class_date: string
  semester: string
  academic_year: string
  class_start_time: string
  class_end_time: string
  total_class_duration: number
  records: { student_id: string; attendance_status: string }[]
}

const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d(:[0-5]\d)?$/

function today() {
  return new Date().toISOString().slice(0, 10)
}

export default function AttendancePage() {
  const { can, user } = useAuth()
  const canWrite = can("attendance:write")

  return (
    <div>
      <PageHeader
        title="Attendance"
        description={
          canWrite
            ? "Mark class attendance (faculty) or monitor and correct records (admin). Submissions are acknowledged immediately; analytics refresh when the pipeline completes."
            : "Your attendance record"
        }
      />
      {canWrite ? <MarkAttendance /> : <MonitorView />}
      {user?.role === "STUDENT" && (
        <p className="mt-4 text-xs text-muted-foreground">
          Showing your attendance across all enrolled courses.
        </p>
      )}
    </div>
  )
}

/* ========================================================================== */
/* Faculty / admin marking mode                                               */
/* ========================================================================== */

function MarkAttendance() {
  const [form, setForm] = useState({
    course_id: "",
    class_date: today(),
    semester: "",
    academic_year: String(new Date().getFullYear()),
    class_start_time: "09:00",
    class_end_time: "10:00",
    total_class_duration: "60",
  })
  const [marks, setMarks] = useState<Record<string, "Present" | "Absent">>({})
  const [receipt, setReceipt] = useState<IngestionResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const queryClient = useQueryClient()

  // Role-scoped course list — faculty see only the courses they teach.
  const courses = useQuery({
    queryKey: ["my-courses"],
    queryFn: () => coursesApi.my(),
  })

  const roster = useQuery<Paginated<Enrollment>>({
    queryKey: ["roster", form.course_id],
    enabled: !!form.course_id,
    queryFn: () =>
      api.get(
        `/enrollments?course_id=${encodeURIComponent(form.course_id)}&enrollment_status=Enrolled&page_size=500`,
      ),
  })

  const submit = useMutation<IngestionResult, ApiError, BulkPayload>({
    mutationFn: (payload) => api.post("/attendance/bulk", payload),
    onSuccess: (result) => {
      setReceipt(result)
      setMarks({})
      queryClient.invalidateQueries({ queryKey: ["attendance"] })
    },
    onError: (err) => setError(err.messageText()),
  })

  const students = roster.data?.rows ?? []

  const allMarked =
    !!form.course_id && students.length > 0 && students.every((s) => marks[s.student_id])

  function markAll(status: "Present" | "Absent") {
    const next: Record<string, "Present" | "Absent"> = {}
    for (const s of students) next[s.student_id] = status
    setMarks(next)
  }

  function handleSubmit() {
    setError(null)
    if (!form.course_id) return setError("Select a course first.")
    if (!students.length) return setError("No enrolled students found for this course.")
    if (!allMarked) return setError("Mark every student on the roster (use Mark all as a shortcut).")
    if (!TIME_RE.test(form.class_start_time) || !TIME_RE.test(form.class_end_time))
      return setError("Class times must be HH:MM (24-hour).")
    if (!form.semester) return setError("Semester is required.")

    const payload: BulkPayload = {
      course_id: form.course_id,
      class_date: form.class_date,
      semester: form.semester,
      academic_year: form.academic_year,
      class_start_time: form.class_start_time,
      class_end_time: form.class_end_time,
      total_class_duration: Number(form.total_class_duration) || 60,
      records: students.map((s) => ({
        student_id: s.student_id,
        attendance_status: marks[s.student_id],
      })),
    }
    submit.mutate(payload)
  }

  return (
    <div className="space-y-6">
      {/* class details */}
      <Card className="p-6">
        <div className="mb-4 flex items-center gap-2">
          <ClipboardCheck className="h-5 w-5 text-primary" />
          <h2 className="text-lg font-semibold">Mark attendance</h2>
        </div>
        <div className="grid gap-4 md:grid-cols-4">
          <Field label="Course">
            <Select
              value={form.course_id}
              onChange={(e) => {
                setMarks({})
                setForm((f) => ({ ...f, course_id: e.target.value }))
              }}
            >
              <option value="">
                {courses.isLoading ? "Loading courses…" : "Select course"}
              </option>
              {(courses.data?.courses ?? []).map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </Select>
          </Field>
          <Field label="Class date">
            <Input
              type="date"
              value={form.class_date}
              onChange={(e) => setForm((f) => ({ ...f, class_date: e.target.value }))}
            />
          </Field>
          <Field label="Semester">
            <Select
              value={form.semester}
              onChange={(e) => setForm((f) => ({ ...f, semester: e.target.value }))}
            >
              <option value="">Select</option>
              {["Fall", "Spring", "Summer"].map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </Select>
          </Field>
          <Field label="Academic year">
            <Input
              value={form.academic_year}
              onChange={(e) => setForm((f) => ({ ...f, academic_year: e.target.value }))}
            />
          </Field>
          <Field label="Start time (HH:MM)">
            <Input
              value={form.class_start_time}
              onChange={(e) => setForm((f) => ({ ...f, class_start_time: e.target.value }))}
            />
          </Field>
          <Field label="End time (HH:MM)">
            <Input
              value={form.class_end_time}
              onChange={(e) => setForm((f) => ({ ...f, class_end_time: e.target.value }))}
            />
          </Field>
          <Field label="Duration (minutes)">
            <Input
              type="number"
              min={1}
              value={form.total_class_duration}
              onChange={(e) => setForm((f) => ({ ...f, total_class_duration: e.target.value }))}
            />
          </Field>
        </div>
      </Card>

      {/* roster */}
      {form.course_id && (
        <Card className="p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-medium">
              Roster ({students.length} enrolled)
              {roster.isFetching ? <span className="ml-2 text-xs text-muted-foreground">refreshing…</span> : null}
            </h3>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" onClick={() => markAll("Present")}>
                <CalendarCheck className="h-3 w-3" /> Mark all present
              </Button>
              <Button size="sm" variant="outline" onClick={() => markAll("Absent")}>
                Mark all absent
              </Button>
            </div>
          </div>

          {roster.isLoading ? (
            <div className="flex justify-center py-12"><Spinner /></div>
          ) : !students.length ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              No actively enrolled students for this course.
            </p>
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>Student</TH>
                  <TH>Status</TH>
                </TR>
              </THead>
              <TBody>
                {students.map((s) => {
                  const mark = marks[s.student_id]
                  return (
                    <TR key={s.student_id}>
                      <TD>
                        <span className="font-mono text-xs">{s.student_id}</span>
                        {s.student_name ? (
                          <span className="ml-2">{s.student_name}</span>
                        ) : null}
                      </TD>
                      <TD>
                        <div className="flex gap-2">
                          {(["Present", "Absent"] as const).map((st) => (
                            <button
                              key={st}
                              type="button"
                              onClick={() => setMarks((m) => ({ ...m, [s.student_id]: st }))}
                              className={`rounded-md border px-3 py-1 text-xs font-medium transition-colors ${
                                mark === st
                                  ? st === "Present"
                                    ? "border-emerald-500 bg-emerald-500/20 text-emerald-400"
                                    : "border-destructive bg-destructive/20 text-destructive"
                                  : "border-border text-muted-foreground hover:border-primary"
                              }`}
                            >
                              {st}
                            </button>
                          ))}
                        </div>
                      </TD>
                    </TR>
                  )
                })}
              </TBody>
            </Table>
          )}

          <div className="mt-4 flex items-center gap-3">
            <Button onClick={handleSubmit} loading={submit.isPending} disabled={!students.length}>
              Submit attendance
            </Button>
            <span className="text-xs text-muted-foreground">
              Already-marked (student, course, date) combinations are skipped server-side and
              reported in the receipt.
            </span>
          </div>
          {error && <p className="mt-2 text-sm text-destructive">{error}</p>}
        </Card>
      )}

      {receipt && <SubmissionReceipt receipt={receipt} />}
    </div>
  )
}

/* ========================================================================== */
/* Monitor / student view                                                     */
/* ========================================================================== */

function MonitorView() {
  const [filters, setFilters] = useState({
    search: "",
    course_id: "",
    status: "",
    date: "",
    page: 1,
  })

  const qs = useMemo(() => {
    const p = new URLSearchParams()
    if (filters.search) p.set("search", filters.search)
    if (filters.course_id) p.set("course_id", filters.course_id)
    if (filters.status) p.set("status", filters.status)
    if (filters.date) p.set("class_date", filters.date)
    p.set("page", String(filters.page))
    p.set("page_size", "25")
    return p.toString()
  }, [filters])

  const attendance = useQuery<Paginated<AttendanceRow>>({
    queryKey: ["attendance", filters],
    queryFn: () => api.get(`/attendance?${qs}`),
  })

  return (
    <Card className="p-4">
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Search</Label>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="w-56 pl-8"
              placeholder="Student ID or name…"
              value={filters.search}
              onChange={(e) => setFilters((f) => ({ ...f, search: e.target.value, page: 1 }))}
            />
          </div>
        </div>
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Date</Label>
          <Input
            type="date"
            className="w-40"
            value={filters.date}
            onChange={(e) => setFilters((f) => ({ ...f, date: e.target.value, page: 1 }))}
          />
        </div>
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Status</Label>
          <Select
            className="w-36"
            value={filters.status}
            onChange={(e) => setFilters((f) => ({ ...f, status: e.target.value, page: 1 }))}
          >
            <option value="">All</option>
            <option value="Present">Present</option>
            <option value="Absent">Absent</option>
            <option value="Late">Late</option>
          </Select>
        </div>
      </div>

      {attendance.isLoading ? (
        <div className="flex justify-center py-12"><Spinner /></div>
      ) : attendance.isError ? (
        <p className="py-8 text-center text-sm text-destructive">
          {(attendance.error as ApiError).messageText()}
        </p>
      ) : (
        <>
          <Table>
            <THead>
              <TR>
                <TH>Date</TH>
                <TH>Student</TH>
                <TH>Course</TH>
                <TH>Status</TH>
                <TH>Attendance %</TH>
                <TH>Semester</TH>
              </TR>
            </THead>
            <TBody>
              {attendance.data?.rows.map((a) => (
                <TR key={a.attendance_id}>
                  <TD>{a.class_date}</TD>
                  <TD>
                    <span className="font-mono text-xs">{a.student_id}</span>
                    {a.student_name ? <span className="ml-2">{a.student_name}</span> : null}
                  </TD>
                  <TD>{a.course_name ?? a.course_id}</TD>
                  <TD>
                    <Badge variant={a.attendance_status === "Present" ? "success" : "destructive"}>
                      {a.attendance_status}
                    </Badge>
                  </TD>
                  <TD>{a.attendance_percentage ?? "—"}</TD>
                  <TD>{a.semester ?? "—"}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
          {!attendance.data?.rows.length && (
            <p className="py-8 text-center text-sm text-muted-foreground">
              No attendance records match the filters.
            </p>
          )}
          <div className="mt-4 flex items-center justify-between text-sm text-muted-foreground">
            <span>{attendance.data?.total ?? 0} records</span>
            <span>Page {filters.page} of {Math.max(attendance.data?.pages ?? 1, 1)}</span>
          </div>
        </>
      )}
    </Card>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label className="text-xs">{label}</Label>
      {children}
    </div>
  )
}