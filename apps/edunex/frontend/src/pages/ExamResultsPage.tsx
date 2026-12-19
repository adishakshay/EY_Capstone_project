import { EntityPage } from "@/components/entity"
import { useAuth } from "@/context/AuthContext"

type ExamResult = {
  result_id: string
  exam_id: string
  student_id: string
  course_id: string
  marks_obtained: number | null
  maximum_marks: number | null
  percentage: number | null
  grade: string | null
  result_status: string | null
  evaluation_date: string
}

export default function ExamResultsPage() {
  const { user } = useAuth()
  return (
    <EntityPage<ExamResult>
      title="Exam Results"
      description="Entered marks publish instantly with an async receipt; percentage, grade and pass/fail are computed by the validated ingestion layer."
      endpoint="exam-results"
      searchPlaceholder="Exam, student, course…"
      writePermission="results:write"
      formTitle="Enter exam result"
      columns={[
        { key: "result_id", header: "Result ID", mono: true },
        { key: "exam_id", header: "Exam", mono: true },
        { key: "student_id", header: "Student", mono: true },
        { key: "course_id", header: "Course", mono: true },
        { key: "marks_obtained", header: "Marks" },
        { key: "maximum_marks", header: "Max" },
        { key: "percentage", header: "%" },
        { key: "grade", header: "Grade", badge: (r) => r.grade },
        { key: "result_status", header: "Result", badge: (r) => r.result_status },
        { key: "evaluation_date", header: "Evaluated" },
      ]}
      filters={[
        {
          name: "grade",
          label: "Grade",
          options: [
            { value: "", label: "All grades" },
            { value: "A", label: "A" },
            { value: "B", label: "B" },
            { value: "C", label: "C" },
            { value: "D", label: "D" },
            { value: "F", label: "F" },
          ],
        },
      ]}
      formFields={[
        { name: "exam_id", label: "Exam ID", required: true, placeholder: "e.g. EXM001" },
        { name: "student_id", label: "Student ID", required: true, placeholder: "e.g. STU001" },
        { name: "course_id", label: "Course ID", required: true, placeholder: "e.g. CRS001" },
        { name: "marks_obtained", label: "Marks obtained", type: "number", required: true, placeholder: "e.g. 72" },
        { name: "maximum_marks", label: "Maximum marks", type: "number", required: true, placeholder: "e.g. 100" },
        { name: "attempt_number", label: "Attempt", type: "number", placeholder: "1" },
        { name: "remarks", label: "Remarks", type: "textarea", placeholder: "Optional feedback" },
      ]}
      derivePayload={(values) => ({
        result_id: `RES${Date.now().toString(36).toUpperCase()}`,
        faculty_id: user?.faculty_id ?? "",
        attempt_number: values.attempt_number || "1",
      })}
      validate={(p) => {
        if (!p.exam_id || !p.student_id || !p.course_id)
          return "Exam ID, student ID and course ID are required."
        if (!p.marks_obtained || !p.maximum_marks)
          return "Marks obtained and maximum marks are required."
        const marks = Number(p.marks_obtained)
        const max = Number(p.maximum_marks)
        if (marks < 0) return "Marks cannot be negative."
        if (max <= 0) return "Maximum marks must be positive."
        if (marks > max) return "Marks cannot exceed maximum marks."
        return null
      }}
      courseDropdown
    />
  )
}