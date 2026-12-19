import { Link, useParams } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { ArrowLeft } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api } from "@/lib/api"
import {
  Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle,
  PageHeader, Spinner, Table, TBody, TD, TH, THead, TR,
} from "@/components/ui"

type Student = {
  student_id: string
  full_name: string
  email: string
  department_name: string
  year_of_study: number | null
  student_status: string
  admission_date: string
  city: string
}

type Profile = {
  student: Student
  enrollments: {
    enrollment_id: string; course_id: string; faculty_id: string | null
    semester: string; academic_year: string; enrollment_status: string
    completion_percentage: number | null; final_grade: string | null
  }[]
  attendance: {
    course_id: string; classes_recorded: number
    average_attendance_percentage: number | null; absent_classes: number
  }[]
  exam_results: {
    result_id: string; exam_id: string; course_id: string
    marks_obtained: number; maximum_marks: number
    percentage: number | null; grade: string | null
    result_status: string | null; evaluation_date: string
  }[]
  submissions: {
    submission_id: string; assignment_id: string; course_id: string
    submission_status: string; marks_obtained: number | null
    maximum_marks: number | null; feedback: string | null
    evaluation_date: string | null
  }[]
  gold: {
    avg_course_completion?: number | null
    avg_attendance?: number | null
    avg_engagement?: number | null
    risk_level?: string | null
    exam_avg?: number | null
    exams_taken?: number | null
    assignment_avg?: number | null
    activities?: number | null
    total_learning_minutes?: number | null
    average_engagement_score?: number | null
  }
}

function fmt(v: number | null | undefined, suffix = "") {
  return v === null || v === undefined ? "—" : `${v}${suffix}`
}

export default function StudentDetailPage() {
  const { studentId } = useParams()
  const { user } = useAuth()

  const profile = useQuery<Profile, ApiError>({
    queryKey: ["student-profile", studentId],
    queryFn: () => api.get(`/students/${studentId}`),
  })

  if (profile.isLoading) {
    return <div className="flex justify-center py-24"><Spinner /></div>
  }
  if (profile.isError) {
    return (
      <div className="py-16 text-center">
        <p className="text-sm text-destructive">{profile.error.messageText()}</p>
        <Button variant="outline" className="mt-4" onClick={() => profile.refetch()}>
          Retry
        </Button>
      </div>
    )
  }

  const p = profile.data!
  const s = p.student
  const g = p.gold
  const riskVariant =
    g.risk_level === "High" ? "destructive"
      : g.risk_level === "Medium" ? "warning"
      : g.risk_level ? "success" : "secondary"

  return (
    <div>
      <Link to={user?.role === "STUDENT" ? "/dashboard" : "/students"}>
        <Button variant="ghost" size="sm" className="mb-2 -ml-2">
          <ArrowLeft className="h-4 w-4" /> Back
        </Button>
      </Link>

      <div className="mb-6 flex flex-wrap items-center gap-4">
        <PageHeader title={s.full_name} description={`${s.student_id} · ${s.department_name} · Year ${s.year_of_study ?? "—"}`} className="mb-0" />
        <div className="flex gap-2">
          <Badge variant={s.student_status === "Active" ? "success" : "secondary"}>{s.student_status}</Badge>
          {g.risk_level && <Badge variant={riskVariant}>Risk: {g.risk_level}</Badge>}
        </div>
      </div>

      {/* gold KPIs */}
      <div className="mb-6 grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {[
          ["Course completion", fmt(g.avg_course_completion, "%")],
          ["Attendance", fmt(g.avg_attendance, "%")],
          ["Exam avg", fmt(g.exam_avg)],
          ["Exams taken", fmt(g.exams_taken)],
          ["Assignment avg", fmt(g.assignment_avg)],
          ["Learning minutes", fmt(g.total_learning_minutes)],
        ].map(([label, value]) => (
          <Card key={label} className="p-4">
            <p className="text-xs text-muted-foreground">{label}</p>
            <p className="text-xl font-semibold">{value}</p>
          </Card>
        ))}
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Enrollments</CardTitle>
            <CardDescription>Course registrations and completion.</CardDescription>
          </CardHeader>
          <CardContent>
            {!p.enrollments.length ? (
              <p className="py-6 text-center text-sm text-muted-foreground">No enrollments yet.</p>
            ) : (
              <Table>
                <THead>
                  <TR><TH>Course</TH><TH>Semester</TH><TH>Status</TH><TH>Completion</TH><TH>Grade</TH></TR>
                </THead>
                <TBody>
                  {p.enrollments.map((e) => (
                    <TR key={e.enrollment_id}>
                      <TD><span className="font-mono text-xs">{e.course_id}</span></TD>
                      <TD>{e.semester} {e.academic_year}</TD>
                      <TD><Badge variant={e.enrollment_status === "Enrolled" ? "secondary" : e.enrollment_status === "Completed" ? "success" : "destructive"}>{e.enrollment_status}</Badge></TD>
                      <TD>{fmt(e.completion_percentage, "%")}</TD>
                      <TD>{e.final_grade ?? "—"}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Attendance by course</CardTitle>
            <CardDescription>From the silver attendance records.</CardDescription>
          </CardHeader>
          <CardContent>
            {!p.attendance.length ? (
              <p className="py-6 text-center text-sm text-muted-foreground">No attendance recorded yet.</p>
            ) : (
              <Table>
                <THead>
                  <TR><TH>Course</TH><TH>Classes</TH><TH>Average %</TH><TH>Absences</TH></TR>
                </THead>
                <TBody>
                  {p.attendance.map((a) => (
                    <TR key={a.course_id}>
                      <TD><span className="font-mono text-xs">{a.course_id}</span></TD>
                      <TD>{a.classes_recorded}</TD>
                      <TD>{fmt(a.average_attendance_percentage, "%")}</TD>
                      <TD>{a.absent_classes}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Exam results</CardTitle>
            <CardDescription>Marks, percentage and grade per exam.</CardDescription>
          </CardHeader>
          <CardContent>
            {!p.exam_results.length ? (
              <p className="py-6 text-center text-sm text-muted-foreground">No exam results yet.</p>
            ) : (
              <Table>
                <THead>
                  <TR><TH>Exam</TH><TH>Course</TH><TH>Marks</TH><TH>%</TH><TH>Grade</TH><TH>Result</TH></TR>
                </THead>
                <TBody>
                  {p.exam_results.map((r) => (
                    <TR key={r.result_id}>
                      <TD><span className="font-mono text-xs">{r.exam_id}</span></TD>
                      <TD><span className="font-mono text-xs">{r.course_id}</span></TD>
                      <TD>{r.marks_obtained}/{r.maximum_marks}</TD>
                      <TD>{fmt(r.percentage)}</TD>
                      <TD>{r.grade && <Badge variant={r.grade === "F" ? "destructive" : "secondary"}>{r.grade}</Badge>}</TD>
                      <TD><Badge variant={r.result_status === "Pass" ? "success" : "destructive"}>{r.result_status ?? "—"}</Badge></TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Assignment submissions</CardTitle>
            <CardDescription>Status, marks and feedback.</CardDescription>
          </CardHeader>
          <CardContent>
            {!p.submissions.length ? (
              <p className="py-6 text-center text-sm text-muted-foreground">No submissions yet.</p>
            ) : (
              <Table>
                <THead>
                  <TR><TH>Assignment</TH><TH>Course</TH><TH>Status</TH><TH>Marks</TH><TH>Feedback</TH></TR>
                </THead>
                <TBody>
                  {p.submissions.map((sub) => (
                    <TR key={sub.submission_id}>
                      <TD><span className="font-mono text-xs">{sub.assignment_id}</span></TD>
                      <TD><span className="font-mono text-xs">{sub.course_id}</span></TD>
                      <TD><Badge variant={sub.submission_status === "Submitted" ? "secondary" : sub.submission_status === "Missing" ? "destructive" : "warning"}>{sub.submission_status}</Badge></TD>
                      <TD>{sub.marks_obtained != null ? `${sub.marks_obtained}/${sub.maximum_marks}` : "—"}</TD>
                      <TD><span className="max-w-48 truncate text-xs">{sub.feedback ?? "—"}</span></TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Personal details</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-2 text-sm sm:grid-cols-3">
          <div><span className="text-muted-foreground">Email: </span>{s.email}</div>
          <div><span className="text-muted-foreground">City: </span>{s.city || "—"}</div>
          <div><span className="text-muted-foreground">Admitted: </span>{s.admission_date}</div>
        </CardContent>
      </Card>
    </div>
  )
}