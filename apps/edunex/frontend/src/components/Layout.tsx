import { useState } from "react"
import { Link, NavLink, Outlet } from "react-router-dom"
import {
  BarChart3, BookOpenCheck, Bot, BrainCircuit, CalendarCheck, ClipboardCheck,
  FileSpreadsheet, FileText, GraduationCap, KeyRound, LayoutDashboard, LineChart,
  LogOut, Menu, School, Settings, ShieldCheck, Sparkles, Target, Users,
  ClipboardList, History, FlaskConical, UserCheck, X,
} from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { Badge } from "@/components/ui"
import { cn } from "@/lib/utils"

/** Sidebar item definition: permission and/or role gate the entry. */
interface NavItem {
  to: string
  label: string
  icon: React.ComponentType<{ className?: string }>
  permission?: string
  roles?: Array<"SUPER_ADMIN" | "ADMIN" | "FACULTY" | "STUDENT">
}

const NAV: Array<{ section: string; items: NavItem[] }> = [
  {
    section: "Overview",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard, permission: "dashboard:read" },
      { to: "/account", label: "My Account", icon: KeyRound },
    ],
  },
  {
    section: "Academics",
    items: [
      { to: "/students", label: "Students", icon: GraduationCap, permission: "students:read" },
      { to: "/courses", label: "Courses", icon: BookOpenCheck, permission: "courses:read" },
      { to: "/faculty", label: "Faculty", icon: School, permission: "faculty:read" },
      { to: "/enrollments", label: "Enrollments", icon: ClipboardList, permission: "enrollments:read" },
      { to: "/attendance", label: "Attendance", icon: CalendarCheck, permission: "attendance:read" },
      { to: "/exams", label: "Exams", icon: FileText, permission: "exams:read" },
      { to: "/exam-results", label: "Exam Results", icon: ClipboardCheck, permission: "results:read" },
      { to: "/assignments", label: "Assignments", icon: FlaskConical, permission: "assignments:read" },
      { to: "/submissions", label: "Submissions", icon: UserCheck, permission: "submissions:read" },
      { to: "/materials", label: "Materials", icon: BookOpenCheck, permission: "materials:read" },
    ],
  },
  {
    section: "Intelligence",
    items: [
      { to: "/analytics", label: "Learning Analytics", icon: LineChart, permission: "analytics:read" },
      { to: "/performance-assistant", label: "AI Performance Assistant", icon: Target, roles: ["STUDENT"] },
      { to: "/assistant", label: "AI Learning Assistant", icon: Sparkles, permission: "ai:ask" },
      { to: "/faculty-assistant", label: "AI Faculty Assistant", icon: Bot, roles: ["FACULTY"] },
      { to: "/genie", label: "AI Analytics Assistant", icon: BrainCircuit, permission: "genie:ask" },
    ],
  },
  {
    section: "Data Operations",
    items: [
      { to: "/upload", label: "CSV Upload Center", icon: FileSpreadsheet, permission: "ingestion:create" },
      { to: "/ingestion-history", label: "Ingestion History", icon: History, permission: "ingestion:read" },
      { to: "/pipeline", label: "Pipeline Monitor", icon: BarChart3, permission: "pipeline:read" },
    ],
  },
  {
    section: "Administration",
    items: [
      { to: "/users", label: "User Management", icon: Users, permission: "users:manage" },
      { to: "/audit", label: "Audit Trail", icon: ShieldCheck, permission: "audit:read" },
      { to: "/settings", label: "Settings", icon: Settings, permission: "settings:manage" },
    ],
  },
]

export default function Layout() {
  const { user, logout } = useAuth()
  const [open, setOpen] = useState(false)

  const roleVariant =
    user?.role === "SUPER_ADMIN" || user?.role === "ADMIN"
      ? "default"
      : user?.role === "FACULTY"
        ? "secondary"
        : "success"

  return (
    <div className="flex min-h-screen">
      {/* Sidebar */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r bg-card transition-transform lg:static lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="flex h-14 items-center gap-2 border-b px-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-primary font-bold text-primary-foreground">
            E
          </div>
          <div className="font-semibold tracking-tight">EDUNEX</div>
          <button className="ml-auto lg:hidden" onClick={() => setOpen(false)}>
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4">
          {NAV.map((group) => {
            const items = group.items.filter(
              (i) =>
                (!i.permission || user?.permissions.includes(i.permission)) &&
                (!i.roles || (user?.role ? i.roles.includes(user.role) : false)),
            )
            if (!items.length) return null
            return (
              <div key={group.section} className="mb-5">
                <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {group.section}
                </p>
                <ul className="space-y-1">
                  {items.map((item) => (
                    <li key={item.to}>
                      <NavLink
                        to={item.to}
                        end={item.to === "/"}
                        onClick={() => setOpen(false)}
                        className={({ isActive }) =>
                          cn(
                            "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                            isActive
                              ? "bg-primary/15 font-medium text-primary"
                              : "text-muted-foreground hover:bg-accent hover:text-foreground",
                          )
                        }
                      >
                        <item.icon className="h-4 w-4" />
                        {item.label}
                      </NavLink>
                    </li>
                  ))}
                </ul>
              </div>
            )
          })}
        </nav>
      </aside>

      {/* Mobile overlay */}
      {open && (
        <div className="fixed inset-0 z-30 bg-black/50 lg:hidden" onClick={() => setOpen(false)} />
      )}

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b bg-background/95 px-4 backdrop-blur">
          <button className="lg:hidden" onClick={() => setOpen(true)}>
            <Menu className="h-5 w-5" />
          </button>
          <div className="ml-auto flex items-center gap-3">
            <Badge variant={roleVariant}>{user?.role ?? ""}</Badge>
            <div className="hidden text-right leading-tight sm:block">
              <div className="text-sm font-medium text-foreground">
                {user?.display_name || user?.user_id}
              </div>
              <div className="text-xs text-muted-foreground">{user?.user_id}</div>
            </div>
            <button
              onClick={logout}
              className="flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
            >
              <LogOut className="h-4 w-4" />
              Sign out
            </button>
          </div>
        </header>
        {user?.must_change_password && (
          <div className="flex items-center gap-2 border-b bg-amber-500/10 px-4 py-2 text-sm text-amber-600">
            <KeyRound className="h-4 w-4 shrink-0" />
            You are signed in with a default password. Please{" "}
            <Link to="/account" className="font-medium underline underline-offset-2">
              change your password
            </Link>{" "}
            now.
          </div>
        )}
        <main className="flex-1 overflow-x-hidden p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}