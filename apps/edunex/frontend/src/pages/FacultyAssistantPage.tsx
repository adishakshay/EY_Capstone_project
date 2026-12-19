/**
 * AI Faculty Academic Analytics & Teaching Assistant (faculty persona).
 *
 * Answers ANY natural-language question over the datasets the faculty
 * member is authorized to see - every SQL query is faculty-scoped
 * server-side (students of their own courses only). KPI cards surface
 * the class-level picture; "Generate class report" produces a
 * shareable report from the same authorized snapshot.
 */

import { useQuery } from "@tanstack/react-query"
import { AlertTriangle, BookOpenCheck, CalendarCheck, ClipboardList } from "lucide-react"
import { api } from "@/lib/api"
import { Card, CardContent, Spinner } from "@/components/ui"
import AssistantChat from "@/components/AssistantChat"

const SUGGESTIONS = [
  "How is attendance across my classes?",
  "How are my students performing in exams?",
  "Which students need support or are at risk?",
  "Which assignments have pending or missing submissions?",
  "Compare performance across the subjects I teach",
  "What teaching recommendations do you have for my classes?",
]

type ClassInsights = {
  courses_taught: Array<{ course_id: string; course_name: string | null; students: number }>
  attendance: {
    per_course: Record<string, { percentage: number | null }>
    students_below_target: { students: unknown[] }
  }
  at_risk_students: { count: number }
  assignments: { count: number }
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

export default function FacultyAssistantPage() {
  const insights = useQuery({
    queryKey: ["assistant-insights"],
    queryFn: () => api.get<ClassInsights>("/faculty/assistant/insights"),
    staleTime: 60_000,
    retry: false,
  })

  const data = insights.data
  const courseCount = data?.courses_taught?.length ?? 0
  const studentCount = (data?.courses_taught ?? []).reduce((n, c) => n + (c.students || 0), 0)
  const belowTarget = data?.attendance?.students_below_target?.students?.length ?? 0

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <AssistantChat
        title="AI Faculty Assistant"
        description="Ask any question about your classes - attendance, performance, at-risk students, assignments, subject comparison. Every answer is computed only from the students and courses you teach."
        placeholder="Ask about attendance, performance, at-risk students, assignments…"
        base="/faculty/assistant"
        suggestions={SUGGESTIONS}
        courseLabel="Course filter (optional)"
        courseHint="Limit analytics and reports to one of the courses you teach - enforced server-side."
        emptyPrompt="Ask anything about your classes"
        emptyHint="Dynamic answers from your authorized academic data - students of your courses only."
        special={{
          label: "Generate class report",
          endpoint: "/faculty/assistant/report",
        }}
      />

      {/* insight cards */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {insights.isLoading ? (
          <div className="col-span-full flex items-center gap-3 py-6 text-sm text-muted-foreground">
            <Spinner /> Loading your class insights…
          </div>
        ) : (
          <>
            <Kpi
              icon={BookOpenCheck}
              label="Courses taught"
              value={String(courseCount)}
              hint={
                courseCount
                  ? `${studentCount} enrolled student${studentCount === 1 ? "" : "s"} across ${courseCount} course${courseCount === 1 ? "" : "s"}`
                  : "No enrollments on record"
              }
            />
            <Kpi
              icon={CalendarCheck}
              label="Students below target"
              value={String(belowTarget)}
              hint="Attendance below the configured target"
            />
            <Kpi
              icon={AlertTriangle}
              label="Students flagged at risk"
              value={String(data?.at_risk_students?.count ?? 0)}
              hint="Indicators only - not failure predictions"
            />
            <Kpi
              icon={ClipboardList}
              label="Assignments"
              value={String(data?.assignments?.count ?? 0)}
              hint="Across the courses you teach"
            />
          </>
        )}
      </div>
    </div>
  )
}
