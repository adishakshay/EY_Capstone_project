import { useRef, useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { BookOpen, FileUp, Plus, Search, Type } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import {
  ApiError, api, coursesApi, materialsApi,
  type MaterialCreateResult, type Paginated,
} from "@/lib/api"
import { SubmissionReceipt } from "@/components/SubmissionReceipt"
import {
  Badge, Button, Card, Input, Label, Modal, PageHeader, Select, Spinner,
  Table, TBody, TD, TH, THead, TR, Textarea,
} from "@/components/ui"

type Material = {
  material_id: string
  course_id: string
  faculty_id: string | null
  material_title: string
  material_type: string
  file_name: string
  subject: string | null
  topic: string | null
  upload_date: string
  approval_status: string
  approved_by: string | null
  document_status: string
}

const MAX_WORDS = 10_000_000

export default function MaterialsPage() {
  const { can } = useAuth()
  const canWrite = can("materials:write")
  const queryClient = useQueryClient()
  const [search, setSearch] = useState("")
  const [approval, setApproval] = useState("")
  const [page, setPage] = useState(1)
  const [showCreate, setShowCreate] = useState(false)
  const [tab, setTab] = useState<"type" | "upload">("type")
  const [formError, setFormError] = useState<string | null>(null)
  const [receipt, setReceipt] = useState<MaterialCreateResult | null>(null)
  const [viewId, setViewId] = useState<string | null>(null)
  const [form, setForm] = useState({
    course_id: "", material_title: "", material_type: "Notes",
    subject: "", topic: "", chapter: "", content: "",
  })
  const fileInput = useRef<HTMLInputElement>(null)

  const list = useQuery<Paginated<Material>, ApiError>({
    queryKey: ["materials-list", search, approval, page],
    queryFn: () => {
      const p = new URLSearchParams()
      if (search) p.set("search", search)
      if (approval) p.set("approval_status", approval)
      p.set("page", String(page))
      p.set("page_size", "25")
      return api.get(`/course_materials_metadata?${p.toString()}`)
    },
  })

  const courses = useQuery({
    queryKey: ["my-courses"],
    queryFn: () => coursesApi.my(),
    enabled: canWrite,
  })

  const view = useQuery({
    queryKey: ["material-content", viewId],
    queryFn: () => materialsApi.content(viewId!),
    enabled: !!viewId,
    retry: false,
  })

  const createTyped = useMutation<MaterialCreateResult, ApiError, typeof form>({
    mutationFn: (body) =>
      materialsApi.create({
        course_id: body.course_id,
        material_title: body.material_title,
        material_type: body.material_type,
        subject: body.subject || null,
        topic: body.topic || null,
        chapter: body.chapter ? Number(body.chapter) : null,
        content: body.content,
      }),
    onSuccess: (res) => {
      setReceipt(res)
      setShowCreate(false)
      setFormError(null)
      setForm({ course_id: "", material_title: "", material_type: "Notes", subject: "", topic: "", chapter: "", content: "" })
      queryClient.invalidateQueries({ queryKey: ["materials-list"] })
    },
    onError: (err) => setFormError(err.messageText()),
  })

  const createUpload = useMutation<MaterialCreateResult, ApiError, FormData>({
    mutationFn: (form) => materialsApi.upload(form),
    onSuccess: (res) => {
      setReceipt(res)
      setShowCreate(false)
      setFormError(null)
      setForm({ course_id: "", material_title: "", material_type: "Notes", subject: "", topic: "", chapter: "", content: "" })
      queryClient.invalidateQueries({ queryKey: ["materials-list"] })
    },
    onError: (err) => setFormError(err.messageText()),
  })

  const words = form.content.trim() ? form.content.trim().split(/\s+/).length : 0
  const baseValid = form.course_id && form.material_title.trim()
  const canSubmit =
    tab === "type"
      ? !!baseValid && words > 0 && words <= MAX_WORDS && !createTyped.isPending
      : !!baseValid && !!fileInput.current?.files?.length && !createUpload.isPending

  function submit() {
    setFormError(null)
    if (!baseValid) {
      setFormError("Course and material title are required.")
      return
    }
    if (tab === "type") {
      if (words > MAX_WORDS) {
        setFormError(`Materials are limited to ${MAX_WORDS.toLocaleString()} words.`)
        return
      }
      createTyped.mutate(form)
    } else {
      const file = fileInput.current?.files?.[0]
      if (!file) {
        setFormError("Choose a .txt or .md file to upload.")
        return
      }
      const fd = new FormData()
      fd.set("course_id", form.course_id)
      fd.set("material_title", form.material_title)
      fd.set("material_type", form.material_type)
      if (form.subject) fd.set("subject", form.subject)
      if (form.topic) fd.set("topic", form.topic)
      if (form.chapter) fd.set("chapter", form.chapter)
      fd.set("file", file)
      createUpload.mutate(fd)
    }
  }

  const rows = list.data?.rows ?? []
  const courseOptions = courses.data?.courses ?? []

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title="Course Materials"
          description={
            canWrite
              ? "Register course materials by typing text or uploading a file. New materials are indexed for the AI assistant."
              : "Approved course materials for your courses. Open one to read its content."
          }
        />
        {canWrite && (
          <Button onClick={() => { setReceipt(null); setShowCreate(true) }}>
            <Plus className="h-4 w-4" /> Add material
          </Button>
        )}
      </div>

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
              placeholder="Title, file, subject, topic…"
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1) }}
            />
          </div>
        </div>
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Approval</Label>
          <Select className="w-44" value={approval} onChange={(e) => { setApproval(e.target.value); setPage(1) }}>
            <option value="">All</option>
            <option value="Pending">Pending</option>
            <option value="Approved">Approved</option>
            <option value="Rejected">Rejected</option>
          </Select>
        </div>
      </div>

      <Card className="p-4">
        {list.isLoading ? (
          <div className="flex justify-center py-12"><Spinner /></div>
        ) : list.isError ? (
          <p className="py-8 text-center text-sm text-destructive">{list.error.messageText()}</p>
        ) : (
          <>
            <Table>
              <THead>
                <TR>
                  <TH>Title</TH>
                  <TH>Course</TH>
                  <TH>Type</TH>
                  <TH>Uploaded</TH>
                  <TH>Approval</TH>
                  <TH>Document</TH>
                  <TH />
                </TR>
              </THead>
              <TBody>
                {rows.map((m) => (
                  <TR key={m.material_id}>
                    <TD className="font-medium">{m.material_title}</TD>
                    <TD><span className="font-mono text-xs">{m.course_id}</span></TD>
                    <TD>{m.material_type}</TD>
                    <TD>{m.upload_date}</TD>
                    <TD><Badge variant={m.approval_status === "Approved" ? "success" : "secondary"}>{m.approval_status}</Badge></TD>
                    <TD><Badge variant={m.document_status === "Active" ? "success" : "secondary"}>{m.document_status}</Badge></TD>
                    <TD>
                      <Button size="sm" variant="ghost" onClick={() => setViewId(m.material_id)}>
                        <BookOpen className="h-3.5 w-3.5" /> View
                      </Button>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
            {!rows.length && (
              <p className="py-8 text-center text-sm text-muted-foreground">No materials match.</p>
            )}
            <div className="mt-4 flex items-center justify-between text-sm text-muted-foreground">
              <span>{list.data?.total ?? 0} records</span>
              <div className="flex items-center gap-3">
                <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Prev</Button>
                <span>Page {page} of {Math.max(list.data?.pages ?? 1, 1)}</span>
                <Button size="sm" variant="outline" disabled={page >= (list.data?.pages ?? 1)} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </div>
            </div>
          </>
        )}
      </Card>

      {showCreate && (
        <Modal open={showCreate} onClose={() => setShowCreate(false)}>
          <Card className="max-h-[85vh] overflow-y-auto">
            <div className="p-6 pt-4">
              <h3 className="font-semibold">Add material</h3>
              <p className="mt-1 text-sm text-muted-foreground">
                Type the text directly or upload a plain-text file (.txt / .md, up to {MAX_WORDS.toLocaleString()} words).
              </p>

              <div className="mt-4 flex gap-2">
                <Button size="sm" variant={tab === "type" ? "default" : "outline"} onClick={() => setTab("type")}>
                  <Type className="h-3.5 w-3.5" /> Type text
                </Button>
                <Button size="sm" variant={tab === "upload" ? "default" : "outline"} onClick={() => setTab("upload")}>
                  <FileUp className="h-3.5 w-3.5" /> Upload file
                </Button>
              </div>

              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                <div className="flex flex-col gap-1">
                  <Label>Course</Label>
                  <Select value={form.course_id} onChange={(e) => setForm({ ...form, course_id: e.target.value })}>
                    <option value="">Select course…</option>
                    {courseOptions.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </Select>
                </div>
                <div className="flex flex-col gap-1">
                  <Label>Material title</Label>
                  <Input
                    value={form.material_title}
                    placeholder="e.g. Week 1 — Course overview"
                    onChange={(e) => setForm({ ...form, material_title: e.target.value })}
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <Label>Type</Label>
                  <Select value={form.material_type} onChange={(e) => setForm({ ...form, material_type: e.target.value })}>
                    <option value="Syllabus">Syllabus</option>
                    <option value="Notes">Notes</option>
                    <option value="Assignment">Assignment</option>
                    <option value="Reference">Reference</option>
                  </Select>
                </div>
                <div className="flex flex-col gap-1">
                  <Label>Subject</Label>
                  <Input value={form.subject} placeholder="e.g. Programming" onChange={(e) => setForm({ ...form, subject: e.target.value })} />
                </div>
                <div className="flex flex-col gap-1">
                  <Label>Topic</Label>
                  <Input value={form.topic} placeholder="e.g. Variables and types" onChange={(e) => setForm({ ...form, topic: e.target.value })} />
                </div>
                <div className="flex flex-col gap-1">
                  <Label>Chapter</Label>
                  <Input value={form.chapter} placeholder="e.g. 1" onChange={(e) => setForm({ ...form, chapter: e.target.value })} />
                </div>
              </div>

              {tab === "type" ? (
                <div className="mt-3 flex flex-col gap-1">
                  <div className="flex items-center justify-between">
                    <Label>Content</Label>
                    <span className={`text-xs ${words > MAX_WORDS ? "text-destructive" : "text-muted-foreground"}`}>
                      {words.toLocaleString()} / {MAX_WORDS.toLocaleString()} words
                    </span>
                  </div>
                  <Textarea
                    rows={10}
                    className="min-h-[220px]"
                    placeholder="Type or paste the material text…"
                    value={form.content}
                    onChange={(e) => setForm({ ...form, content: e.target.value })}
                  />
                </div>
              ) : (
                <div className="mt-3 flex flex-col gap-1">
                  <Label>File (.txt or .md)</Label>
                  <input
                    ref={fileInput}
                    type="file"
                    accept=".txt,.md"
                    className="text-sm"
                  />
                  <p className="text-xs text-muted-foreground">The file content is stored and indexed for the AI assistant.</p>
                </div>
              )}

              {formError && <p className="mt-3 text-sm text-destructive">{formError}</p>}
              <div className="mt-4 flex justify-end gap-2">
                <Button variant="outline" onClick={() => setShowCreate(false)}>Cancel</Button>
                <Button loading={createTyped.isPending || createUpload.isPending} disabled={!canSubmit} onClick={submit}>
                  <Plus className="h-4 w-4" /> Add material
                </Button>
              </div>
            </div>
          </Card>
        </Modal>
      )}

      {viewId && (
        <Modal open={!!viewId} onClose={() => setViewId(null)}>
          <Card className="max-h-[85vh] overflow-y-auto">
            <div className="p-6 pt-4">
              <h3 className="font-semibold">Material content</h3>
              {view.isLoading ? (
                <div className="flex justify-center py-10"><Spinner /></div>
              ) : view.isError ? (
                <p className="py-6 text-sm text-destructive">
                  {(view.error as ApiError).messageText()}
                </p>
              ) : (
                <div className="mt-3 space-y-3">
                  <p className="text-xs text-muted-foreground">
                    {view.data?.course_id} · {view.data?.word_count?.toLocaleString()} words
                  </p>
                  <pre className="whitespace-pre-wrap rounded-md border bg-muted/30 p-4 font-sans text-sm leading-relaxed">
                    {view.data?.content}
                  </pre>
                </div>
              )}
              <div className="mt-4 flex justify-end">
                <Button variant="outline" onClick={() => setViewId(null)}>Close</Button>
              </div>
            </div>
          </Card>
        </Modal>
      )}
    </div>
  )
}