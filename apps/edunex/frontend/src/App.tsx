import { lazy, Suspense } from "react"
import { Navigate, Route, Routes } from "react-router-dom"
import { useAuth } from "@/context/AuthContext"
import { Spinner } from "@/components/ui"

const LoginPage = lazy(() => import("@/pages/LoginPage"))
const Layout = lazy(() => import("@/components/Layout"))
const DashboardPage = lazy(() => import("@/pages/DashboardPage"))
const StudentsPage = lazy(() => import("@/pages/StudentsPage"))
const StudentDetailPage = lazy(() => import("@/pages/StudentDetailPage"))
const CoursesPage = lazy(() => import("@/pages/CoursesPage"))
const FacultyPage = lazy(() => import("@/pages/FacultyPage"))
const EnrollmentsPage = lazy(() => import("@/pages/EnrollmentsPage"))
const AttendancePage = lazy(() => import("@/pages/AttendancePage"))
const ExamsPage = lazy(() => import("@/pages/ExamsPage"))
const ExamResultsPage = lazy(() => import("@/pages/ExamResultsPage"))
const AssignmentsPage = lazy(() => import("@/pages/AssignmentsPage"))
const SubmissionsPage = lazy(() => import("@/pages/SubmissionsPage"))
const AnalyticsPage = lazy(() => import("@/pages/AnalyticsPage"))
const UploadCenterPage = lazy(() => import("@/pages/UploadCenterPage"))
const IngestionHistoryPage = lazy(() => import("@/pages/IngestionHistoryPage"))
const PipelinePage = lazy(() => import("@/pages/PipelinePage"))
const LearningAssistantPage = lazy(() => import("@/pages/LearningAssistantPage"))
const StudentPerformanceAssistantPage = lazy(() => import("@/pages/StudentPerformanceAssistantPage"))
const FacultyAssistantPage = lazy(() => import("@/pages/FacultyAssistantPage"))
const GenieAnalyticsPage = lazy(() => import("@/pages/GenieAnalyticsPage"))
const UsersPage = lazy(() => import("@/pages/UsersPage"))
const AuditPage = lazy(() => import("@/pages/AuditPage"))
const SettingsPage = lazy(() => import("@/pages/SettingsPage"))
const MaterialsPage = lazy(() => import("@/pages/MaterialsPage"))
const AccountPage = lazy(() => import("@/pages/AccountPage"))

function Loading() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <Spinner className="h-8 w-8" />
    </div>
  )
}

function Protected({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <Loading />
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <Protected>
              <Layout />
            </Protected>
          }
        >
          <Route index element={<DashboardPage />} />
          <Route path="students" element={<StudentsPage />} />
          <Route path="students/:studentId" element={<StudentDetailPage />} />
          <Route path="courses" element={<CoursesPage />} />
          <Route path="faculty" element={<FacultyPage />} />
          <Route path="enrollments" element={<EnrollmentsPage />} />
          <Route path="attendance" element={<AttendancePage />} />
          <Route path="exams" element={<ExamsPage />} />
          <Route path="exam-results" element={<ExamResultsPage />} />
          <Route path="assignments" element={<AssignmentsPage />} />
          <Route path="submissions" element={<SubmissionsPage />} />
          <Route path="materials" element={<MaterialsPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="upload" element={<UploadCenterPage />} />
          <Route path="ingestion-history" element={<IngestionHistoryPage />} />
          <Route path="pipeline" element={<PipelinePage />} />
          <Route path="assistant" element={<LearningAssistantPage />} />
          <Route path="performance-assistant" element={<StudentPerformanceAssistantPage />} />
          <Route path="faculty-assistant" element={<FacultyAssistantPage />} />
          <Route path="genie" element={<GenieAnalyticsPage />} />
          <Route path="users" element={<UsersPage />} />
          <Route path="audit" element={<AuditPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="account" element={<AccountPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  )
}