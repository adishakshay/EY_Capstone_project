import { EntityPage } from "@/components/entity"
import { useAuth } from "@/context/AuthContext"

type Assignment = {
  assignment_id: string
  assignment_name: string
  course_id: string
  faculty_id: string | null
  assigned_date: string
  due_date: string
  maximum_marks: number | null
  assignment_type: string
  difficulty_level: string
  assignment_status: string
}

function today() {
  return new Date().toISOString().slice(0, 10)
}

export default function AssignmentsPage() {
  const { user } = useAuth()
  return (
    <EntityPage<Assignment>
      title="Assignments"
      description="Course assignments. Faculty create and evaluate assignments for their courses; students see their own."
      endpoint="assignments"
      searchPlaceholder="Assignment ID, name, course…"
      writePermission="assignments:write"
      formTitle="Create assignment"
      columns={[
        { key: "assignment_id", header: "ID", mono: true },
        { key: "assignment_name", header: "Name" },
        { key: "course_id", header: "Course", mono: true },
        { key: "assigned_date", header: "Assigned" },
        { key: "due_date", header: "Due" },
        { key: "maximum_marks", header: "Max marks" },
        { key: "assignment_type", header: "Type" },
        { key: "difficulty_level", header: "Difficulty" },
        { key: "assignment_status", header: "Status", badge: (r) => r.assignment_status },
      ]}
      filters={[
        {
          name: "status",
          label: "Status",
          options: [
            { value: "", label: "All" },
            { value: "Active", label: "Active" },
            { value: "Closed", label: "Closed" },
          ],
        },
      ]}
      formFields={[
        { name: "assignment_name", label: "Assignment name", required: true, placeholder: "e.g. Week 5 exercises" },
        { name: "course_id", label: "Course ID", required: true, placeholder: "e.g. CRS001" },
        { name: "due_date", label: "Due date", type: "date" },
        { name: "maximum_marks", label: "Maximum marks", type: "number", required: true, placeholder: "e.g. 50" },
        {
          name: "assignment_type",
          label: "Type",
          type: "select",
          options: [
            { value: "Individual", label: "Individual" },
            { value: "Group", label: "Group" },
          ],
        },
        {
          name: "difficulty_level",
          label: "Difficulty",
          type: "select",
          options: [
            { value: "Easy", label: "Easy" },
            { value: "Medium", label: "Medium" },
            { value: "Hard", label: "Hard" },
          ],
        },
        { name: "assignment_description", label: "Description", type: "textarea", placeholder: "Instructions for students" },
      ]}
      derivePayload={(values) => ({
        assignment_id: `ASG${Date.now().toString(36).toUpperCase()}`,
        faculty_id: user?.faculty_id ?? "",
        assigned_date: values.assigned_date || today(),
        assignment_status: "Active",
      })}
      validate={(p) => {
        if (!p.assignment_name || !p.course_id || !p.maximum_marks)
          return "Assignment name, course ID and maximum marks are required."
        if (Number(p.maximum_marks) <= 0) return "Maximum marks must be positive."
        return null
      }}
      courseDropdown
    />
  )
}