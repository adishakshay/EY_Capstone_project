import { useMemo, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { Search } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api, type Paginated } from "@/lib/api"
import {
  Badge, Button, Card, Input, Label, PageHeader, Select, Spinner,
  Table, TBody, TD, TH, THead, TR,
} from "@/components/ui"

type Row = Record<string, string | number | null>

const TABS = [
  { kind: "performance", label: "Performance", desc: "Per-student exam and assignment averages (gold_student_performance)" },
  { kind: "attendance", label: "Attendance", desc: "Per-student course attendance (gold_student_attendance)" },
  { kind: "engagement", label: "Engagement", desc: "LMS activity and engagement scores (gold_student_engagement)" },
  { kind: "dropout-risk", label: "Dropout Risk", desc: "Risk levels combining completion, attendance and engagement (gold_dropout_risk_features)" },
  { kind: "course-performance", label: "Courses", desc: "Average exam percentage and pass counts (gold_course_performance)" },
  { kind: "course-completion", label: "Completion", desc: "Enrollment completion per course (gold_course_completion)" },
  { kind: "faculty-performance", label: "Faculty", desc: "Teaching load and student outcomes (gold_faculty_performance)" },
] as const

type TabKind = (typeof TABS)[number]["kind"]

const RISK_COLORS: Record<string, "destructive" | "warning" | "success"> = {
  High: "destructive",
  Medium: "warning",
  Low: "success",
}

function fmtCell(value: string | number | null): string {
  if (value === null || value === undefined) return "—"
  if (typeof value === "number")
    return Number.isInteger(value) ? String(value) : value.toFixed(1)
  return value
}

export default function AnalyticsPage() {
  const { user } = useAuth()
  const [tab, setTab] = useState<TabKind>("performance")
  const [department, setDepartment] = useState("")
  const [courseId, setCourseId] = useState("")
  const [riskLevel, setRiskLevel] = useState("")
  const [below, setBelow] = useState("")
  const [search, setSearch] = useState("")

  const activeTab = TABS.find((t) => t.kind === tab)!

  const qs = useMemo(() => {
    const p = new URLSearchParams()
    if (department) p.set("department", department)
    if (courseId) p.set("course_id", courseId)
    if (riskLevel) p.set("risk_level", riskLevel)
    if (below) p.set("below", below)
    return p.toString()
  }, [department, courseId, riskLevel, below])

  const data = useQuery<Paginated<Row>>({
    queryKey: ["analytics", tab, qs],
    queryFn: () => api.get(`/analytics/${tab}?${qs}`),
  })

  const options = useQuery<Record<string, string[]>>({
    queryKey: ["dashboard-filters"],
    queryFn: () => api.get("/dashboard/filters"),
  })

  const rows = useMemo(() => {
    const all = data.data?.rows ?? []
    if (!search) return all
    const q = search.toLowerCase()
    return all.filter((r) =>
      Object.values(r).some(
        (v) => v !== null && String(v).toLowerCase().includes(q),
      ),
    )
  }, [data.data, search])

  const headers = rows.length ? Object.keys(rows[0]) : []

  return (
    <div>
      <PageHeader
        title="Learning Analytics"
        description={
          user?.role === "STUDENT"
            ? "Your personal analytics (server-scoped to your records)."
            : "Gold-layer analytics computed by the medallion pipeline — always current as of the latest pipeline run."
        }
      />

      {/* tabs */}
      <div className="mb-4 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <Button
            key={t.kind}
            size="sm"
            variant={t.kind === tab ? "default" : "outline"}
            onClick={() => setTab(t.kind)}
          >
            {t.label}
          </Button>
        ))}
      </div>
      <p className="mb-4 text-sm text-muted-foreground">{activeTab.desc}</p>

      {/* filters */}
      <div className="mb-4 flex flex-wrap items-end gap-3">
        {tab === "performance" && (
          <div className="flex flex-col gap-1">
            <Label className="text-xs">Department</Label>
            <Select
              className="w-44"
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
            >
              <option value="">All departments</option>
              {(options.data?.departments ?? []).map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </Select>
          </div>
        )}
        {tab === "attendance" && (
          <>
            <div className="flex flex-col gap-1">
              <Label className="text-xs">Course</Label>
              <Select
                className="w-44"
                value={courseId}
                onChange={(e) => setCourseId(e.target.value)}
              >
                <option value="">All courses</option>
                {(options.data?.courses ?? []).map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </Select>
            </div>
            <div className="flex flex-col gap-1">
              <Label className="text-xs">Attendance below (%)</Label>
              <Input
                type="number"
                className="w-36"
                placeholder="e.g. 75"
                value={below}
                onChange={(e) => setBelow(e.target.value)}
              />
            </div>
          </>
        )}
        {tab === "dropout-risk" && (
          <div className="flex flex-col gap-1">
            <Label className="text-xs">Risk level</Label>
            <Select
              className="w-36"
              value={riskLevel}
              onChange={(e) => setRiskLevel(e.target.value)}
            >
              <option value="">All levels</option>
              <option value="High">High</option>
              <option value="Medium">Medium</option>
              <option value="Low">Low</option>
            </Select>
          </div>
        )}
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Filter rows</Label>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="w-56 pl-8"
              placeholder="Filter displayed rows…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>
      </div>

      {/* table */}
      <Card className="p-4">
        {data.isLoading ? (
          <div className="flex justify-center py-12"><Spinner /></div>
        ) : data.isError ? (
          <p className="py-8 text-center text-sm text-destructive">
            {(data.error as ApiError).messageText()}
          </p>
        ) : !rows.length ? (
          <p className="py-8 text-center text-sm text-muted-foreground">
            No rows match the filters.
          </p>
        ) : (
          <Table>
            <THead>
              <TR>
                {headers.map((h) => (
                  <TH key={h}>{h.replace(/_/g, " ")}</TH>
                ))}
              </TR>
            </THead>
            <TBody>
              {rows.map((row, i) => (
                <TR key={i}>
                  {headers.map((h) => (
                    <TD key={h}>
                      {h === "risk_level" && row[h] ? (
                        <Badge variant={RISK_COLORS[String(row[h])] ?? "secondary"}>
                          {String(row[h])}
                        </Badge>
                      ) : h.endsWith("_id") || h === "student_id" ? (
                        <span className="font-mono text-xs">{fmtCell(row[h])}</span>
                      ) : (
                        fmtCell(row[h])
                      )}
                    </TD>
                  ))}
                </TR>
              ))}
            </TBody>
          </Table>
        )}
        {rows.length > 0 && (
          <p className="mt-3 text-xs text-muted-foreground">
            Showing {rows.length} of {data.data?.total ?? rows.length} rows
            {tab === "dropout-risk" && " — sorted High risk first"}.
          </p>
        )}
      </Card>
    </div>
  )
}