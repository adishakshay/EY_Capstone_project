import { EntityPage } from "@/components/entity"
import { useAuth } from "@/context/AuthContext"

type Submission = {
  submission_id: string
  assignment_id: string
  student_id: string
  course_id: string
  submission_date: string
  submission_status: string
  marks_obtained: number | null
  maximum_marks: number | null
  feedback: string | null
  evaluation_date: string | null
}

function today() {
  return new Date().toISOString().slice(0, 10)
}

export default function SubmissionsPage() {
  const { user } = useAuth()
  return (
    <EntityPage<Submission>
      title="Submissions"
      description={
        "Assignment submissions. Faculty record submissions and enter marks/feedback; " +
        "students see their own submissions."
      }
      endpoint="assignment-submissions"
      searchPlaceholder="Assignment, student, course…"
      writePermission="submissions:write"
      formTitle="Record submission"
      columns={[
        { key: "submission_id", header: "ID", mono: true },
        { key: "assignment_id", header: "Assignment", mono: true },
        { key: "student_id", header: "Student", mono: true },
        { key: "course_id", header: "Course", mono: true },
        { key: "submission_date", header: "Submitted" },
        { key: "submission_status", header: "Status", badge: (r) => r.submission_status },
        { key: "marks_obtained", header: "Marks" },
        { key: "maximum_marks", header: "Max" },
        { key: "feedback", header: "Feedback" },
        { key: "evaluation_date", header: "Evaluated" },
      ]}
      filters={[
        {
          name: "status",
          label: "Status",
          options: [
            { value: "", label: "All" },
            { value: "Submitted", label: "Submitted" },
            { value: "Late", label: "Late" },
            { value: "Missing", label: "Missing" },
          ],
        },
      ]}
      formFields={[
        { name: "assignment_id", label: "Assignment ID", required: true, placeholder: "e.g. ASG001" },
        {
          name: "student_id",
          label: "Student ID",
          required: true,
          placeholder: "e.g. STU001",
          hint: "Leave blank to record your own submission" ,
        },
        { name: "course_id", label: "Course ID", required: true, placeholder: "e.g. CRS001" },
        { name: "maximum_marks", label: "Maximum marks", type: "number", required: true, placeholder: "e.g. 50" },
        {
          name: "submission_status",
          label: "Status",
          type: "select",
          options: [
            { value: "Submitted", label: "Submitted" },
            { value: "Late", label: "Late" },
            { value: "Missing", label: "Missing" },
          ],
        },
        { name: "marks_obtained", label: "Marks obtained", type: "number", placeholder: "Leave blank until evaluated" },
        { name: "feedback", label: "Feedback", type: "textarea", placeholder: "Evaluator feedback" },
      ]}
      derivePayload={(values) => ({
        submission_id: `SUB${Date.now().toString(36).toUpperCase()}`,
        // Students always submit as themselves; faculty record others' work.
        student_id: user?.role === "STUDENT" ? (user.student_id ?? "") : values.student_id,
        submission_date: today(),
        evaluated_by: user?.user_id ?? "",
        ...(values.marks_obtained ? { evaluation_date: today() } : {}),
      })}
      validate={(p) => {
        if (!p.assignment_id || !p.course_id || !p.student_id)
          return "Assignment ID, student ID and course ID are required."
        if (!p.maximum_marks || Number(p.maximum_marks) <= 0)
          return "Maximum marks must be positive."
        if (p.marks_obtained && Number(p.marks_obtained) > Number(p.maximum_marks))
          return "Marks cannot exceed maximum marks."
        return null
      }}
      courseDropdown
    />
  )
}