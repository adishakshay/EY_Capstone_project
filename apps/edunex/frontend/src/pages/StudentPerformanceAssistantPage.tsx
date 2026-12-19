/**
 * AI Student Performance & Learning Assistant (student persona).
 *
 * KPI insight cards are computed by the backend from the student's own
 * records (attendance from actual Present/Late statuses, weak subjects,
 * pending assignments); the chat answers any question about those
 * records and can generate a weekly study plan grounded in real data.
 */

import { useQuery } from "@tanstack/react-query"
import { CalendarCheck, ClipboardList, GraduationCap, Target } from "lucide-react"
import { api } from "@/lib/api"
import { Card, CardContent, Spinner } from "@/components/ui"
import AssistantChat from "@/components/AssistantChat"

const SUGGESTIONS = [
  "How is my academic progress this semester?",
  "What is my attendance and how can I improve it?",
  "Which subjects am I weak in and how do I improve?",
  "What assignments do I still need to submit?",
  "Which exams are coming up for me?",
  "How can I improve my overall performance?",
]

type AttendanceSummary = {
  attendance_target_percentage: number
  overall: {
    percentage: number | null
    meets_target: boolean
    attended: number
    total_classes: number
  } | null
  per_course: Array<{ course_id: string; percentage: number | null }>
}

type PerformanceSummary = {
  course_averages: Record<string, number | null>
  weak_subjects_below_threshold: { courses: string[] }
  pending_assignments: { count: number }
  upcoming_exams: Array<{ exam_name: string; course_id: string; exam_date: string | null }>
}

function Kpi({
  icon: Icon,
  label,
  value,
  hint,
}: {
  icon: React.ComponentType<{ className?: string }>
  label: string
  value: string
  hint?: string
}) {
  return (
    <Card>
      <CardContent className="flex items-center gap-3 pt-6">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary/15">
          <Icon className="h-5 w-5 text-primary" />
        </div>
        <div className="min-w-0">
          <p className="text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            {label}
          </p>
          <p className="truncate text-lg font-semibold">{value}</p>
          {hint && <p className="truncate text-[11px] text-muted-foreground">{hint}</p>}
        </div>
      </CardContent>
    </Card>
  )
}

export default function StudentPerformanceAssistantPage() {
  const attendance = useQuery({
    queryKey: ["assistant-attendance"],
    queryFn: () => api.get<AttendanceSummary>("/student/assistant/attendance"),
    staleTime: 60_000,
    retry: false,
  })
  const performance = useQuery({
    queryKey: ["assistant-performance"],
    queryFn: () => api.get<PerformanceSummary>("/student/assistant/performance"),
    staleTime: 60_000,
    retry: false,
  })

  const att = attendance.data
  const perf = performance.data
  const weak = perf?.weak_subjects_below_threshold?.courses ?? []

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <AssistantChat
        title="AI Performance Assistant"
        description="Ask anything about your academic records - progress, attendance, weak subjects, assignments and exams. Answers use only your own authorized data, computed in the backend."
        placeholder="Ask about your progress, attendance, subjects, assignments…"
        base="/student/assistant"
        suggestions={SUGGESTIONS}
        courseLabel="Course context (for material questions)"
        courseHint="Pick one of your enrolled courses when asking about course content - enforced server-side."
        emptyPrompt="Ask anything about your academic performance"
        emptyHint="Every figure is computed from your own records - never invented."
        special={{
          label: "Generate study plan",
          endpoint: "/student/assistant/study-plan",
        }}
      />

      {/* insight cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {attendance.isLoading || performance.isLoading ? (
          <div className="col-span-full flex items-center gap-3 py-6 text-sm text-muted-foreground">
            <Spinner /> Loading your academic insights…
          </div>
        ) : (
          <>
            <Kpi
              icon={CalendarCheck}
              label="Attendance"
              value={
                att?.overall?.percentage != null
                  ? `${att.overall.percentage}%`
                  : "—"
              }
              hint={
                att?.overall
                  ? `${att.overall.attended}/${att.overall.total_classes} classes (target ${att.attendance_target_percentage}%)`
                  : "No attendance records yet"
              }
            />
            <Kpi
              icon={Target}
              label="Weak subjects"
              value={weak.length ? String(weak.length) : "0"
              }
              hint={weak.length ? weak.slice(0, 2).join(", ") : "None below threshold"}
            />
            <Kpi
              icon={ClipboardList}
              label="Pending assignments"
              value={String(perf?.pending_assignments?.count ?? 0)}
              hint="Assignments without an accepted submission"
            />
            <Kpi
              icon={GraduationCap}
              label="Upcoming exams"
              value={String(perf?.upcoming_exams?.length ?? 0)}
              hint={
                perf?.upcoming_exams?.[0]?.exam_name
                  ? `Next: ${perf.upcoming_exams[0].exam_name}`
                  : "None scheduled"
              }
            />
          </>
        )}
      </div>
    </div>
  )
}
