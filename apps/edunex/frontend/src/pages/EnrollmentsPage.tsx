import { EntityPage } from "@/components/entity"
import { useAuth } from "@/context/AuthContext"

type Enrollment = {
  enrollment_id: string
  student_id: string
  course_id: string
  faculty_id: string | null
  semester: string
  academic_year: string
  enrollment_status: string
  completion_percentage: number | null
  final_grade: string | null
}

export default function EnrollmentsPage() {
  const { user } = useAuth()
  return (
    <EntityPage<Enrollment>
      title="Enrollments"
      description="Course registrations. Admins manage enrollments; students and faculty see their own."
      endpoint="enrollments"
      searchPlaceholder="Student, course, enrollment ID…"
      writePermission="enrollments:write"
      formTitle="Enroll student in course"
      columns={[
        { key: "enrollment_id", header: "Enrollment ID", mono: true },
        { key: "student_id", header: "Student", mono: true },
        { key: "course_id", header: "Course", mono: true },
        { key: "faculty_id", header: "Faculty", mono: true },
        { key: "semester", header: "Semester" },
        { key: "academic_year", header: "Year" },
        { key: "completion_percentage", header: "Completion %" },
        { key: "final_grade", header: "Grade" },
        { key: "enrollment_status", header: "Status", badge: (r) => r.enrollment_status },
      ]}
      filters={[
        {
          name: "semester",
          label: "Semester",
          options: [
            { value: "", label: "All" },
            { value: "Fall", label: "Fall" },
            { value: "Spring", label: "Spring" },
            { value: "Summer", label: "Summer" },
          ],
        },
        {
          name: "status",
          label: "Status",
          options: [
            { value: "", label: "All" },
            { value: "Enrolled", label: "Enrolled" },
            { value: "Completed", label: "Completed" },
            { value: "Dropped", label: "Dropped" },
          ],
        },
      ]}
      formFields={[
        { name: "student_id", label: "Student ID", required: true, placeholder: "e.g. STU001" },
        { name: "course_id", label: "Course ID", required: true, placeholder: "e.g. CRS001" },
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
        { name: "academic_year", label: "Academic year", placeholder: String(new Date().getFullYear()) },
      ]}
      derivePayload={() => ({
        enrollment_id: `ENR${Date.now().toString(36).toUpperCase()}`,
        faculty_id: user?.faculty_id ?? "",
        enrollment_status: "Enrolled",
        enrollment_date: new Date().toISOString().slice(0, 10),
      })}
      validate={(p) => {
        if (!p.student_id || !p.course_id)
          return "Student ID and course ID are required."
        return null
      }}
    />
  )
}