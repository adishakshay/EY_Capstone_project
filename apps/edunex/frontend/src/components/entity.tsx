import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Plus, Search } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api, coursesApi, type IngestionResult, type Paginated } from "@/lib/api"
import { SubmissionReceipt } from "@/components/SubmissionReceipt"
import {
  Badge, Button, Card, Input, Label, PageHeader, Select, Spinner, Textarea,
  Table, TBody, TD, TH, THead, TR,
} from "@/components/ui"

/**
 * Generic role-aware entity page: filtered silver-layer list + optional write
 * form whose submission goes through the async ingestion flow (receipt +
 * polling). Used by exams, results, assignments, submissions, courses,
 * enrollments, faculty and calendar pages.
 */

export type FormField = {
  name: string
  label: string
  type?: "text" | "number" | "date" | "select" | "textarea"
  options?: { value: string; label: string }[]
  required?: boolean
  placeholder?: string
  hint?: string
}

export type EntityColumn<T> = {
  key: keyof T & string
  header: string
  mono?: boolean
  badge?: (row: T) => string | null | undefined
  format?: (value: unknown) => string
}

export type EntityFilter = {
  name: string
  label: string
  options: { value: string; label: string }[]
}

export interface EntityPageProps<T extends Record<string, unknown>> {
  title: string
  description: string
  endpoint: string
  columns: EntityColumn<T>[]
  filters?: EntityFilter[]
  searchPlaceholder?: string
  writePermission?: string
  formTitle: string
  formFields: FormField[]
  /** Extra server-side filter params that apply to every list request. */
  fixedFilters?: Record<string, string>
  /** Values computed at submit time (auto IDs, dates, role ids). */
  derivePayload?: (values: Record<string, string>) => Record<string, string>
  /** Optional pre-submit hook; return error message to abort. */
  validate?: (payload: Record<string, string>) => string | null
  /** Render any course_id form field as a role-scoped dropdown (GET /my/courses):
   *  students see enrolled courses, faculty only the courses they teach. */
  courseDropdown?: boolean
}

export function EntityPage<T extends Record<string, unknown>>({
  title,
  description,
  endpoint,
  columns,
  filters = [],
  searchPlaceholder = "Search…",
  writePermission,
  formTitle,
  formFields,
  fixedFilters = {},
  derivePayload,
  validate,
  courseDropdown = false,
}: EntityPageProps<T>) {
  const { can } = useAuth()
  const [search, setSearch] = useState("")
  const [filterValues, setFilterValues] = useState<Record<string, string>>({})
  const [page, setPage] = useState(1)
  const [showForm, setShowForm] = useState(false)
  const [receipt, setReceipt] = useState<IngestionResult | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const queryClient = useQueryClient()

  const qs = () => {
    const p = new URLSearchParams()
    if (search) p.set("search", search)
    for (const [k, v] of Object.entries({ ...fixedFilters, ...filterValues })) {
      if (v) p.set(k, v)
    }
    p.set("page", String(page))
    p.set("page_size", "25")
    return p.toString()
  }

  const list = useQuery<Paginated<T>>({
    queryKey: [endpoint, search, filterValues, fixedFilters, page],
    queryFn: () => api.get(`/${endpoint}?${qs()}`),
  })

  const create = useMutation<IngestionResult, ApiError, Record<string, string>>({
    mutationFn: (payload) => api.post(`/${endpoint}`, payload),
    onSuccess: (result) => {
      setReceipt(result)
      setShowForm(false)
      setFormError(null)
      queryClient.invalidateQueries({ queryKey: [endpoint] })
    },
    onError: (err) => setFormError(err.messageText()),
  })

  function handleSubmit(values: Record<string, string>) {
    const payload = { ...values }
    if (derivePayload) Object.assign(payload, derivePayload(values))
    const problem = validate?.(payload)
    if (problem) {
      setFormError(problem)
      return
    }
    setFormError(null)
    create.mutate(payload)
  }

  const canWrite = writePermission ? can(writePermission) : false

  // Role-scoped course options — students: enrolled courses, faculty: taught.
  const myCourses = useQuery({
    queryKey: ["my-courses"],
    queryFn: () => coursesApi.my(),
    enabled: courseDropdown && canWrite,
  })

  const effectiveFields = courseDropdown
    ? formFields.map((f) =>
        f.name === "course_id"
          ? {
              ...f,
              type: "select" as const,
              options: (myCourses.data?.courses ?? []).map((c) => ({
                value: c,
                label: c,
              })),
            }
          : f,
      )
    : formFields

  const rows = list.data?.rows ?? []

  return (
    <div>
      <PageHeader title={title} description={description} />

      {canWrite && !showForm && (
        <Button className="mb-4" onClick={() => { setReceipt(null); setShowForm(true) }}>
          <Plus className="h-4 w-4" /> {formTitle}
        </Button>
      )}

      {showForm && (
        <Card className="mb-6 p-6">
          <EntityForm
            title={formTitle}
            fields={effectiveFields}
            submitting={create.isPending}
            error={formError}
            onSubmit={handleSubmit}
            onCancel={() => setShowForm(false)}
          />
        </Card>
      )}

      {receipt && (
        <div className="mb-6">
          <SubmissionReceipt receipt={receipt} />
        </div>
      )}

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Search</Label>
          <div className="relative">
            <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              className="w-56 pl-8"
              placeholder={searchPlaceholder}
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1) }}
            />
          </div>
        </div>
        {filters.map((f) => (
          <div key={f.name} className="flex flex-col gap-1">
            <Label className="text-xs">{f.label}</Label>
            <Select
              className="w-44"
              value={filterValues[f.name] ?? ""}
              onChange={(e) => {
                setFilterValues((v) => ({ ...v, [f.name]: e.target.value }))
                setPage(1)
              }}
            >
              {f.options.map((o) => (
                <option key={o.value} value={o.value}>{o.label}</option>
              ))}
            </Select>
          </div>
        ))}
      </div>

      <Card className="p-4">
        {list.isLoading ? (
          <div className="flex justify-center py-12"><Spinner /></div>
        ) : list.isError ? (
          <p className="py-8 text-center text-sm text-destructive">
            {(list.error as ApiError).messageText()}
          </p>
        ) : (
          <>
            <Table>
              <THead>
                <TR>
                  {columns.map((c) => (
                    <TH key={c.key}>{c.header}</TH>
                  ))}
                </TR>
              </THead>
              <TBody>
                {rows.map((row, i) => (
                  <TR key={(row[columns[0].key] as string) ?? i}>
                    {columns.map((c) => {
                      const value = row[c.key]
                      return (
                        <TD key={c.key}>
                          {c.badge && c.badge(row) ? (
                            <Badge variant="secondary">{String(c.badge(row))}</Badge>
                          ) : c.mono ? (
                            <span className="font-mono text-xs">{fmt(value, c)}</span>
                          ) : (
                            fmt(value, c)
                          )}
                        </TD>
                      )
                    })}
                  </TR>
                ))}
              </TBody>
            </Table>
            {!rows.length && (
              <p className="py-8 text-center text-sm text-muted-foreground">
                No records match the filters.
              </p>
            )}
            <div className="mt-4 flex items-center justify-between text-sm text-muted-foreground">
              <span>{list.data?.total ?? 0} records</span>
              <div className="flex items-center gap-3">
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                >
                  Prev
                </Button>
                <span>
                  Page {page} of {Math.max(list.data?.pages ?? 1, 1)}
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  disabled={page >= (list.data?.pages ?? 1)}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </Button>
              </div>
            </div>
          </>
        )}
      </Card>
    </div>
  )
}

function fmt(value: unknown, c: { format?: (v: unknown) => string }) {
  if (value === null || value === undefined || value === "") return "—"
  return c.format ? c.format(value) : String(value)
}

/* ========================================================================== */

export function EntityForm({
  title,
  fields,
  submitting,
  error,
  onSubmit,
  onCancel,
}: {
  title: string
  fields: FormField[]
  submitting: boolean
  error?: string | null
  onSubmit: (values: Record<string, string>) => void
  onCancel: () => void
}) {
  const [values, setValues] = useState<Record<string, string>>(() => {
    const init: Record<string, string> = {}
    for (const f of fields) {
      init[f.name] = f.type === "select" ? (f.options?.[0]?.value ?? "") : ""
    }
    return init
  })

  function submit() {
    onSubmit(values)
  }

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={(e) => { e.preventDefault(); submit() }}
      noValidate
    >
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="grid gap-4 md:grid-cols-3">
        {fields.map((f) => (
          <div key={f.name} className={`flex flex-col gap-1.5 ${f.type === "textarea" ? "md:col-span-3" : ""}`}>
            <Label className="text-xs">
              {f.label}
              {f.required ? <span className="text-destructive"> *</span> : null}
            </Label>
            {f.type === "select" ? (
              <Select
                value={values[f.name]}
                onChange={(e) => setValues((v) => ({ ...v, [f.name]: e.target.value }))}
              >
                {(f.options ?? []).map((o) => (
                  <option key={o.value} value={o.value}>{o.label}</option>
                ))}
              </Select>
            ) : f.type === "textarea" ? (
              <Textarea
                rows={3}
                placeholder={f.placeholder}
                value={values[f.name]}
                onChange={(e) => setValues((v) => ({ ...v, [f.name]: e.target.value }))}
              />
            ) : (
              <Input
                type={f.type ?? "text"}
                placeholder={f.placeholder}
                value={values[f.name]}
                onChange={(e) => setValues((v) => ({ ...v, [f.name]: e.target.value }))}
              />
            )}
            {f.hint && <p className="text-[11px] text-muted-foreground">{f.hint}</p>}
          </div>
        ))}
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
      <div className="flex items-center gap-2">
        <Button type="submit" loading={submitting}>
          Submit
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        The submission is validated immediately and processed asynchronously through the
        Bronze → Silver → Gold pipeline; you will get a receipt with live status.
      </p>
    </form>
  )
}