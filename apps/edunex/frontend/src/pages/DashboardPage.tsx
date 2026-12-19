import { useQuery } from "@tanstack/react-query"
import {
  Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer,
  Tooltip, XAxis, YAxis,
} from "recharts"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api, type DashboardSummary, type SeriesPoint } from "@/lib/api"
import { formatNumber } from "@/lib/utils"
import {
  Badge, Card, CardContent, CardDescription, CardHeader, CardTitle,
  PageHeader, Spinner, Table, TBody, TD, TH, THead, TR,
} from "@/components/ui"

type GoldRollup = {
  avg_course_completion?: number
  avg_attendance?: number
  avg_engagement?: number
  risk_level?: string
  exam_avg?: number
  exams_taken?: number
  assignment_avg?: number
  activities?: number
  total_learning_minutes?: number
  average_engagement_score?: number
}

type StudentDashboard = {
  student: Record<string, string | number | null>
  enrollments: {
    course_id: string
    semester: string
    academic_year: string
    enrollment_status: string
    completion_percentage: number | null
    final_grade: string | null
  }[]
  attendance: {
    course_id: string
    classes_recorded: number
    average_attendance_percentage: number | null
    absent_classes: number
  }[]
  exam_results: {
    result_id: string
    exam_id: string
    course_id: string
    percentage: number | null
    grade: string | null
    result_status: string
    evaluation_date: string
  }[]
  gold?: GoldRollup
  upcoming_exams: { exam_id: string; exam_name: string; course_id: string; exam_date: string }[]
  upcoming_assignments: { assignment_id: string; assignment_name: string; course_id: string; due_date: string }[]
  calendar: { event_name: string; event_date: string; event_type: string; description: string }[]
}

type FacultyDashboard = {
  courses: {
    course_id: string
    students: number
    avg_completion: number | null
    avg_attendance: number | null
    avg_exam: number | null
  }[]
}

export default function DashboardPage() {
  const { user } = useAuth()

  return (
    <div>
      <PageHeader
        title={`Welcome, ${user?.display_name || user?.user_id || "there"}`}
        description={
          user?.role === "STUDENT"
            ? "Your personal learning overview — courses, attendance, results and what's coming up."
            : user?.role === "FACULTY"
              ? "Your assigned courses — enrollment, attendance and performance at a glance."
              : "Institution-wide overview computed live from the gold analytics layer."
        }
      />
      {user?.role === "STUDENT" ? (
        <StudentView />
      ) : user?.role === "FACULTY" ? (
        <FacultyView />
      ) : (
        <AdminView />
      )}
    </div>
  )
}

/* ========================================================================== */
/* Student                                                                    */
/* ========================================================================== */

function StudentView() {
  const { user } = useAuth()
  const dash = useQuery<StudentDashboard>({
    queryKey: ["dashboard-student", user?.student_id],
    enabled: !!user?.student_id,
    queryFn: () => api.get("/dashboard/student"),
  })

  if (dash.isLoading) return <div className="flex justify-center py-24"><Spinner /></div>
  if (dash.isError)
    return (
      <p className="py-12 text-center text-sm text-destructive">
        {(dash.error as ApiError).messageText()}
      </p>
    )
  const d = dash.data!
  const gold = d.gold ?? {}

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <Kpi label="Course completion" value={gold.avg_course_completion} suffix="%" />
        <Kpi label="Attendance" value={gold.avg_attendance} suffix="%" />
        <Kpi label="Exam average" value={gold.exam_avg} suffix="%" />
        <Kpi label="Engagement score" value={gold.average_engagement_score ?? gold.avg_engagement} />
        <Kpi
          label="Risk level"
          value={gold.risk_level ?? "—"}
          badge={gold.risk_level}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Upcoming exams</CardTitle>
            <CardDescription>Scheduled exams in your enrolled courses</CardDescription>
          </CardHeader>
          <CardContent>
            <SimpleTable
              rows={d.upcoming_exams.map((e) => ({
                key: e.exam_id,
                cells: [e.exam_name, e.course_id, e.exam_date],
              }))}
              headers={["Exam", "Course", "Date"]}
              empty="No upcoming exams."
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Assignments due</CardTitle>
            <CardDescription>Active assignments in your enrolled courses</CardDescription>
          </CardHeader>
          <CardContent>
            <SimpleTable
              rows={d.upcoming_assignments.map((a) => ({
                key: a.assignment_id,
                cells: [a.assignment_name, a.course_id, a.due_date],
              }))}
              headers={["Assignment", "Course", "Due"]}
              empty="Nothing due right now."
            />
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>My courses</CardTitle>
          <CardDescription>Enrollment progress per course</CardDescription>
        </CardHeader>
        <CardContent>
          <SimpleTable
            rows={d.enrollments.map((e) => ({
              key: `${e.course_id}-${e.semester}-${e.academic_year}`,
              cells: [
                e.course_id,
                e.semester,
                `${e.completion_percentage ?? 0}%`,
                e.final_grade ?? "—",
                e.enrollment_status,
              ],
              badge: e.enrollment_status,
            }))}
            headers={["Course", "Semester", "Completion", "Grade", "Status"]}
            empty="No enrollments yet."
          />
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Attendance by course</CardTitle>
          </CardHeader>
          <CardContent>
            {d.attendance.length ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.attendance.map((a) => ({
                    label: a.course_id,
                    value: a.average_attendance_percentage ?? 0,
                  }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis dataKey="label" stroke="hsl(var(--muted-foreground))" fontSize={11} />
                    <YAxis domain={[0, 100]} stroke="hsl(var(--muted-foreground))" fontSize={11} />
                    <Tooltip
                      contentStyle={{
                        background: "hsl(var(--card))",
                        border: "1px solid hsl(var(--border))",
                        borderRadius: 8,
                      }}
                    />
                    <Bar dataKey="value" fill="hsl(var(--primary))" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p className="py-8 text-center text-sm text-muted-foreground">
                No attendance records yet.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Institution calendar</CardTitle>
            <CardDescription>Upcoming academic events</CardDescription>
          </CardHeader>
          <CardContent>
            <SimpleTable
              rows={d.calendar.map((e, i) => ({
                key: i,
                cells: [e.event_date, e.event_name, e.event_type],
              }))}
              headers={["Date", "Event", "Type"]}
              empty="No upcoming events."
            />
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

/* ========================================================================== */
/* Faculty                                                                    */
/* ========================================================================== */

function FacultyView() {
  const { user } = useAuth()
  const dash = useQuery<FacultyDashboard>({
    queryKey: ["dashboard-faculty", user?.faculty_id],
    enabled: !!user?.faculty_id,
    queryFn: () => api.get("/dashboard/faculty"),
  })

  if (dash.isLoading) return <div className="flex justify-center py-24"><Spinner /></div>
  if (dash.isError)
    return (
      <p className="py-12 text-center text-sm text-destructive">
        {(dash.error as ApiError).messageText()}
      </p>
    )
  const courses = dash.data?.courses ?? []

  const totals = {
    courses: courses.length,
    students: courses.reduce((n, c) => n + c.students, 0),
    attendance:
      courses.filter((c) => c.avg_attendance != null).length
        ? Math.round(
            courses.reduce((n, c) => n + (c.avg_attendance ?? 0), 0) /
              courses.filter((c) => c.avg_attendance != null).length,
          )
        : null,
    exam:
      courses.filter((c) => c.avg_exam != null).length
        ? Math.round(
            courses.reduce((n, c) => n + (c.avg_exam ?? 0), 0) /
              courses.filter((c) => c.avg_exam != null).length,
          )
        : null,
  }

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Kpi label="Assigned courses" value={totals.courses} />
        <Kpi label="Enrolled students" value={totals.students} />
        <Kpi label="Avg attendance" value={totals.attendance} suffix="%" />
        <Kpi label="Avg exam score" value={totals.exam} suffix="%" />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>My courses</CardTitle>
          <CardDescription>Scoped to the courses you teach (silver layer)</CardDescription>
        </CardHeader>
        <CardContent>
          <SimpleTable
            rows={courses.map((c) => ({
              key: c.course_id,
              cells: [
                c.course_id,
                formatNumber(c.students),
                c.avg_completion != null ? `${c.avg_completion}%` : "—",
                c.avg_attendance != null ? `${c.avg_attendance}%` : "—",
                c.avg_exam != null ? `${c.avg_exam}%` : "—",
              ],
            }))}
            headers={["Course", "Students", "Avg completion", "Avg attendance", "Avg exam"]}
            empty="No assigned courses found."
          />
        </CardContent>
      </Card>

      {courses.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Course performance comparison</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={courses.flatMap((c) => [
                    { label: c.course_id, metric: "Attendance", value: c.avg_attendance ?? 0 },
                    { label: c.course_id, metric: "Exam score", value: c.avg_exam ?? 0 },
                    { label: c.course_id, metric: "Completion", value: c.avg_completion ?? 0 },
                  ])}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                  <XAxis dataKey="label" stroke="hsl(var(--muted-foreground))" fontSize={11} />
                  <YAxis domain={[0, 100]} stroke="hsl(var(--muted-foreground))" fontSize={11} />
                  <Tooltip
                    contentStyle={{
                      background: "hsl(var(--card))",
                      border: "1px solid hsl(var(--border))",
                      borderRadius: 8,
                    }}
                  />
                  <Bar dataKey="value" fill="hsl(var(--primary))" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}

/* ========================================================================== */
/* Admin / Super Admin — institution KPIs + gold-driven charts                  */
/* ========================================================================== */

function AdminView() {
  const dash = useQuery<DashboardSummary>({
    queryKey: ["dashboard-summary"],
    queryFn: () => api.get("/dashboard/summary"),
  })

  if (dash.isLoading) return <div className="flex justify-center py-24"><Spinner /></div>
  if (dash.isError)
    return (
      <p className="py-12 text-center text-sm text-destructive">
        {(dash.error as ApiError).messageText()}
      </p>
    )

  const s = dash.data?.summary ?? {}
  const charts = dash.data?.charts ?? {}

  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-8">
        <Kpi label="Students" value={s.total_students} />
        <Kpi label="Active students" value={s.active_students} />
        <Kpi label="Courses" value={s.total_courses} />
        <Kpi label="Faculty" value={s.total_faculty} />
        <Kpi label="Attendance" value={s.overall_attendance_percentage} suffix="%" />
        <Kpi label="Avg exam" value={s.average_exam_performance} suffix="%" />
        <Kpi label="Completion" value={s.course_completion_rate} suffix="%" />
        <Kpi label="At-risk students" value={s.at_risk_students} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <TrendCard title="Enrollment trend" description="Monthly enrollments (silver)" data={charts.enrollment_trend} />
        <TrendCard title="Attendance trend" description="Average attendance % per month" data={charts.attendance_trend} />
        <TrendCard title="Engagement trend" description="Average LMS engagement score per month" data={charts.engagement_trend} />
        <BarCard title="Grade distribution" description="Exam results by grade" data={charts.grade_distribution} />
        <BarCard title="Department distribution" description="Students per department" data={charts.department_distribution} />
        <BarCard title="Dropout risk" description="Students by risk level (gold)" data={charts.risk_distribution} />
        <BarCard title="Course performance" description="Average exam % by course (gold)" data={charts.course_performance} />
        <BarCard title="Course completion" description="Average completion % by course (gold)" data={charts.course_completion} />
      </div>
    </div>
  )
}

/* ========================================================================== */
/* Shared building blocks                                                     */
/* ========================================================================== */

function Kpi({
  label,
  value,
  suffix,
  badge,
}: {
  label: string
  value: number | string | null | undefined
  suffix?: string
  badge?: string
}) {
  const display =
    typeof value === "number" ? `${formatNumber(value)}${suffix ?? ""}` : (value ?? "—")
  const badgeVariant =
    badge === "High" ? "destructive" : badge === "Medium" ? "warning" : "success"
  return (
    <Card className="p-4">
      <p className="text-xs text-muted-foreground">{label}</p>
      {badge ? (
        <Badge variant={badgeVariant} className="mt-2">{badge}</Badge>
      ) : (
        <p className="mt-1 text-2xl font-bold tabular-nums">{display}</p>
      )}
    </Card>
  )
}

function TrendCard({
  title,
  description,
  data,
}: {
  title: string
  description: string
  data?: SeriesPoint[]
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        {data?.length ? (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="label" stroke="hsl(var(--muted-foreground))" fontSize={11} />
                <YAxis stroke="hsl(var(--muted-foreground))" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    background: "hsl(var(--card))",
                    border: "1px solid hsl(var(--border))",
                    borderRadius: 8,
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="value"
                  stroke="hsl(var(--primary))"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="py-8 text-center text-sm text-muted-foreground">No data yet.</p>
        )}
      </CardContent>
    </Card>
  )
}

const BAR_COLORS = [
  "hsl(var(--primary))",
  "#38bdf8",
  "#34d399",
  "#fbbf24",
  "#f87171",
  "#a78bfa",
  "#f472b6",
  "#4ade80",
]

function BarCard({
  title,
  description,
  data,
}: {
  title: string
  description: string
  data?: SeriesPoint[]
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent>
        {data?.length ? (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis
                  dataKey="label"
                  stroke="hsl(var(--muted-foreground))"
                  fontSize={10}
                  interval={0}
                  angle={-25}
                  textAnchor="end"
                  height={55}
                />
                <YAxis stroke="hsl(var(--muted-foreground))" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    background: "hsl(var(--card))",
                    border: "1px solid hsl(var(--border))",
                    borderRadius: 8,
                  }}
                />
                <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                  {data.map((_, i) => (
                    <Cell key={i} fill={BAR_COLORS[i % BAR_COLORS.length]} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="py-8 text-center text-sm text-muted-foreground">No data yet.</p>
        )}
      </CardContent>
    </Card>
  )
}

function SimpleTable({
  headers,
  rows,
  empty,
}: {
  headers: string[]
  rows: { key: string | number; cells: (string | number | null)[]; badge?: string }[]
  empty: string
}) {
  if (!rows.length)
    return <p className="py-6 text-center text-sm text-muted-foreground">{empty}</p>
  return (
    <Table>
      <THead>
        <TR>
          {headers.map((h) => (
            <TH key={h}>{h}</TH>
          ))}
        </TR>
      </THead>
      <TBody>
        {rows.map((r) => (
          <TR key={r.key}>
            {r.cells.map((c, i) => (
              <TD key={i}>{c ?? "—"}</TD>
            ))}
          </TR>
        ))}
      </TBody>
    </Table>
  )
}