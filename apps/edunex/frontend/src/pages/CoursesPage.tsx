import { EntityPage } from "@/components/entity"

type Course = {
  course_id: string
  course_name: string
  course_code: string
  department_id: string
  course_category: string
  credits: number | null
  semester: string | null
  total_marks: number | null
  passing_marks: number | null
  course_level: string
  course_status: string
}

export default function CoursesPage() {
  return (
    <EntityPage<Course>
      title="Courses"
      description="The course catalog. Admins manage courses; faculty and students see the courses relevant to them."
      endpoint="courses"
      searchPlaceholder="Course ID, name, code…"
      writePermission="courses:write"
      formTitle="Create course"
      columns={[
        { key: "course_id", header: "Course ID", mono: true },
        { key: "course_name", header: "Name" },
        { key: "course_code", header: "Code", mono: true },
        { key: "department_id", header: "Department" },
        { key: "course_category", header: "Category" },
        { key: "credits", header: "Credits" },
        { key: "course_level", header: "Level" },
        { key: "course_status", header: "Status", badge: (r) => r.course_status },
      ]}
      filters={[
        {
          name: "status",
          label: "Status",
          options: [
            { value: "", label: "All" },
            { value: "Active", label: "Active" },
            { value: "Inactive", label: "Inactive" },
          ],
        },
      ]}
      formFields={[
        { name: "course_name", label: "Course name", required: true, placeholder: "e.g. Data Engineering" },
        { name: "course_code", label: "Course code", required: true, placeholder: "e.g. DE101" },
        { name: "department_id", label: "Department ID", required: true, placeholder: "e.g. computer_science" },
        {
          name: "course_category",
          label: "Category",
          type: "select",
          options: [
            { value: "Technical", label: "Technical" },
            { value: "Non-Technical", label: "Non-Technical" },
          ],
        },
        { name: "credits", label: "Credits", type: "number", placeholder: "e.g. 3" },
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
        { name: "duration_weeks", label: "Duration (weeks)", type: "number", placeholder: "e.g. 15" },
        { name: "total_classes", label: "Total classes", type: "number", placeholder: "e.g. 45" },
        { name: "total_marks", label: "Total marks", type: "number", placeholder: "e.g. 100" },
        { name: "passing_marks", label: "Passing marks", type: "number", placeholder: "e.g. 40" },
        {
          name: "course_level",
          label: "Level",
          type: "select",
          options: [
            { value: "Beginner", label: "Beginner" },
            { value: "Intermediate", label: "Intermediate" },
            { value: "Advanced", label: "Advanced" },
          ],
        },
      ]}
      derivePayload={() => ({
        course_id: `CRS${Date.now().toString(36).toUpperCase()}`,
        course_status: "Active",
      })}
      validate={(p) => {
        if (!p.course_name || !p.course_code || !p.department_id)
          return "Course name, code and department are required."
        if (p.total_marks && p.passing_marks && Number(p.passing_marks) >= Number(p.total_marks))
          return "Passing marks must be lower than total marks."
        return null
      }}
    />
  )
}