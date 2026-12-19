import { EntityPage } from "@/components/entity"

type FacultyMember = {
  faculty_id: string
  faculty_name: string
  email: string
  department_name: string
  designation: string
  specialization: string
  joining_date: string
  employment_status: string
  experience_years: number | null
}

export default function FacultyPage() {
  return (
    <EntityPage<FacultyMember>
      title="Faculty"
      description="Teaching staff directory. Admins manage faculty records."
      endpoint="faculty"
      searchPlaceholder="Faculty ID, name, email…"
      writePermission="faculty:write"
      formTitle="Create faculty record"
      columns={[
        { key: "faculty_id", header: "Faculty ID", mono: true },
        { key: "faculty_name", header: "Name" },
        { key: "email", header: "Email" },
        { key: "department_name", header: "Department" },
        { key: "designation", header: "Designation" },
        { key: "specialization", header: "Specialization" },
        { key: "joining_date", header: "Joined" },
        { key: "employment_status", header: "Status", badge: (r) => r.employment_status },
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
        { name: "faculty_name", label: "Full name", required: true, placeholder: "e.g. Dr. Jane Smith" },
        { name: "email", label: "Email", required: true, placeholder: "jane@university.edu" },
        { name: "phone_number", label: "Phone", placeholder: "+1 555 0100" },
        { name: "department_name", label: "Department name", required: true, placeholder: "Computer Science" },
        {
          name: "designation",
          label: "Designation",
          type: "select",
          options: [
            { value: "Professor", label: "Professor" },
            { value: "Associate Professor", label: "Associate Professor" },
            { value: "Assistant Professor", label: "Assistant Professor" },
          ],
        },
        { name: "specialization", label: "Specialization", placeholder: "e.g. Machine Learning" },
        { name: "joining_date", label: "Joining date", type: "date" },
        { name: "experience_years", label: "Experience (years)", type: "number", placeholder: "e.g. 10" },
      ]}
      derivePayload={(values) => ({
        faculty_id: `FAC${Date.now().toString(36).toUpperCase()}`,
        department_id: (values.department_name || "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, ""),
        employment_status: "Active",
        joining_date: values.joining_date || new Date().toISOString().slice(0, 10),
      })}
      validate={(p) => {
        if (!p.faculty_name || !p.email || !p.department_name)
          return "Name, email and department are required."
        return null
      }}
    />
  )
}