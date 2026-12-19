import { EntityPage } from "@/components/entity"
import { useAuth } from "@/context/AuthContext"

type Exam = {
  exam_id: string
  exam_name: string
  course_id: string
  faculty_id: string | null
  exam_type: string
  exam_date: string
  semester: string | null
  maximum_marks: number | null
  passing_marks: number | null
  exam_status: string
}

function today() {
  return new Date().toISOString().slice(0, 10)
}

export default function ExamsPage() {
  const { user } = useAuth()
  return (
    <EntityPage<Exam>
      title="Exams"
      description="Scheduled and completed exams. Faculty create exams for their courses; admins manage all exams."
      endpoint="exams"
      searchPlaceholder="Exam ID, name, course…"
      writePermission="exams:write"
      formTitle="Create exam"
      columns={[
        { key: "exam_id", header: "Exam ID", mono: true },
        { key: "exam_name", header: "Name" },
        { key: "course_id", header: "Course", mono: true },
        { key: "exam_type", header: "Type" },
        { key: "exam_date", header: "Date" },
        { key: "maximum_marks", header: "Max marks" },
        { key: "passing_marks", header: "Passing" },
        { key: "exam_status", header: "Status", badge: (r) => r.exam_status },
      ]}
      filters={[
        {
          name: "status",
          label: "Status",
          options: [
            { value: "", label: "All statuses" },
            { value: "Scheduled", label: "Scheduled" },
            { value: "Completed", label: "Completed" },
            { value: "Cancelled", label: "Cancelled" },
          ],
        },
        {
          name: "semester",
          label: "Semester",
          options: [
            { value: "", label: "All semesters" },
            { value: "Fall", label: "Fall" },
            { value: "Spring", label: "Spring" },
            { value: "Summer", label: "Summer" },
          ],
        },
      ]}
      formFields={[
        { name: "exam_name", label: "Exam name", required: true, placeholder: "e.g. Midterm 1" },
        { name: "course_id", label: "Course ID", required: true, placeholder: "e.g. CRS001" },
        {
          name: "exam_type",
          label: "Type",
          type: "select",
          options: [
            { value: "Internal", label: "Internal" },
            { value: "Midterm", label: "Midterm" },
            { value: "Final", label: "Final" },
          ],
        },
        { name: "exam_date", label: "Exam date", type: "date" },
        {
          name: "semester",
          label: "Semester",
          type: "select",
          options: [
            { value: "Fall", label: "Fall" },
            { value: "Spring", label: "Spring" },
            { value: "Summer", label: "Summer" },
          ],
        },
        { name: "maximum_marks", label: "Maximum marks", type: "number", required: true, placeholder: "e.g. 100" },
        { name: "passing_marks", label: "Passing marks", type: "number", placeholder: "e.g. 40" },
        { name: "exam_duration_minutes", label: "Duration (minutes)", type: "number", placeholder: "e.g. 90" },
        { name: "academic_year", label: "Academic year", placeholder: String(new Date().getFullYear()) },
      ]}
      derivePayload={(values) => ({
        exam_id: `EXM${Date.now().toString(36).toUpperCase()}`,
        // Link to the creating faculty (empty for admin-created exams).
        faculty_id: user?.faculty_id ?? "",
        exam_status: "Scheduled",
        exam_date: values.exam_date || today(),
      })}
      validate={(p) => {
        if (!p.exam_name || !p.course_id || !p.maximum_marks)
          return "Exam name, course ID and maximum marks are required."
        if (Number(p.maximum_marks) <= 0) return "Maximum marks must be positive."
        if (p.passing_marks && Number(p.passing_marks) >= Number(p.maximum_marks))
          return "Passing marks must be lower than maximum marks."
        return null
      }}
      fixedFilters={{}}
      courseDropdown
    />
  )
}