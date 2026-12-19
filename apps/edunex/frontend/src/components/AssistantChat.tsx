/**
 * Shared conversational UI for the AI Student & Faculty Assistants.
 *
 * One component, two personas (spec: shared backend framework):
 *   - server-stored history hydrates the thread on first load
 *   - suggested questions cover the spec scenarios for each persona
 *   - an optional "special action" button hits study-plan / report
 *   - answers render through the safe minimal Markdown component
 *   - loading, error and rate-limit states all have dedicated UI
 *
 * The backend is the security boundary: the persona-scoped endpoints
 * resolve the caller from the JWT, rate-limit and audit every turn.
 */

import { useEffect, useRef, useState } from "react"
import { useMutation, useQuery } from "@tanstack/react-query"
import { Bot, FileText, Send, Sparkles, Trash2, User, Wand2 } from "lucide-react"
import { ApiError, api, coursesApi } from "@/lib/api"
import {
  Badge, Button, Card, CardContent, Label, PageHeader, Select, Spinner, Textarea,
} from "@/components/ui"
import Markdown from "@/components/Markdown"

export type AssistantSource = {
  document_name?: string
  file_name?: string
  page_number?: number | null
}

export type AssistantChatResult = {
  answer: string
  category?: string
  sources?: AssistantSource[]
}

type AssistantTurn = {
  role: "user" | "assistant"
  text: string
  sources?: AssistantSource[]
}

type HistoryResponse = {
  history: Array<{
    role: string
    text?: string
    message_text?: string
    created_at: string
  }>
}

export interface SpecialAction {
  label: string
  endpoint: string
  body?: () => unknown
}

export default function AssistantChat({
  title,
  description,
  suggestions,
  placeholder,
  base,
  special,
  courseLabel,
  courseHint,
  emptyPrompt,
  emptyHint,
}: {
  title: string
  description: string
  suggestions: string[]
  placeholder: string
  base: string
  special?: SpecialAction
  courseLabel: string
  courseHint: string
  emptyPrompt: string
  emptyHint: string
}) {
  const [question, setQuestion] = useState("")
  const [courseId, setCourseId] = useState("")
  const [turns, setTurns] = useState<AssistantTurn[]>([])
  const [error, setError] = useState<string | null>(null)
  const [hydrated, setHydrated] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)

  // Server-stored conversation history (per-user, persona-scoped).
  const history = useQuery({
    queryKey: ["assistant-history", base],
    queryFn: () => api.get<HistoryResponse>(`${base}/history`),
    staleTime: Infinity,
    retry: false,
  })

  useEffect(() => {
    if (history.data && !hydrated) {
      setTurns(
        history.data.history.map((r) => ({
          role: r.role === "user" ? ("user" as const) : ("assistant" as const),
          // Backend returns "text"; "message_text" kept as a tolerant fallback.
          text: r.text ?? r.message_text ?? "",
        })),
      )
      setHydrated(true)
    }
  }, [history.data, hydrated])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [turns.length])

  // Course context for course-material questions (server re-checks scope).
  const myCourses = useQuery({
    queryKey: ["my-courses"],
    queryFn: () => coursesApi.my(),
    staleTime: 5 * 60 * 1000,
  })
  const courses = myCourses.data?.courses ?? []

  const ask = useMutation<AssistantChatResult, ApiError, string>({
    mutationFn: (text) =>
      api.post(`${base}/chat`, {
        question: text,
        ...(courseId ? { course_id: courseId } : {}),
      }),
    onSuccess: (res, text) => {
      setTurns((c) => [
        ...c,
        { role: "user", text },
        { role: "assistant", text: res.answer, sources: res.sources },
      ])
      setQuestion("")
      setError(null)
    },
    onError: (err) => setError(err.messageText()),
  })

  const runSpecial = useMutation<AssistantChatResult, ApiError, void>({
    mutationFn: () => api.post(special!.endpoint, special!.body ? special!.body() : {}),
    onSuccess: (res) => {
      setTurns((c) => [
        ...c,
        { role: "user", text: special!.label },
        { role: "assistant", text: res.answer },
      ])
      setError(null)
    },
    onError: (err) => setError(err.messageText()),
  })

  const clearHistory = useMutation<{ status: string }, ApiError, void>({
    mutationFn: () => api.del(`${base}/history`),
    onSuccess: () => {
      setTurns([])
      setError(null)
    },
    onError: (err) => setError(err.messageText()),
  })

  function submit(q?: string) {
    const text = (q ?? question).trim()
    if (text.length < 3) {
      setError("Ask a question of at least 3 characters.")
      return
    }
    setError(null)
    ask.mutate(text)
  }

  const busy = ask.isPending || runSpecial.isPending

  return (
    <div className="mx-auto max-w-4xl">
      <PageHeader title={title} description={description} />

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <Label className="text-xs">{courseLabel}</Label>
          <Select
            className="w-72"
            value={courseId}
            onChange={(e) => setCourseId(e.target.value)}
          >
            <option value="">All my courses</option>
            {courses.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </Select>
        </div>
        <p className="max-w-md text-[11px] text-muted-foreground">{courseHint}</p>
        {!!turns.length && (
          <Button
            variant="outline"
            size="sm"
            className="ml-auto"
            loading={clearHistory.isPending}
            onClick={() => clearHistory.mutate()}
          >
            <Trash2 className="h-4 w-4" /> Clear conversation
          </Button>
        )}
      </div>

      {/* conversation */}
      <Card className="mb-4">
        <CardContent className="space-y-4 pt-6">
          {history.isLoading && (
            <div className="flex items-center gap-3 py-8 text-sm text-muted-foreground">
              <Spinner /> Loading your conversation history…
            </div>
          )}

          {!turns.length && !busy && (
            <div className="flex flex-col items-center gap-3 py-8 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary/15">
                <Sparkles className="h-6 w-6 text-primary" />
              </div>
              <div>
                <p className="font-medium">{emptyPrompt}</p>
                <p className="text-sm text-muted-foreground">{emptyHint}</p>
              </div>
            </div>
          )}

          {turns.map((turn, i) => (
            <div key={i} className="flex gap-3">
              <div
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${
                  turn.role === "user"
                    ? "bg-muted text-muted-foreground"
                    : "bg-primary/15 text-primary"
                }`}
              >
                {turn.role === "user" ? (
                  <User className="h-4 w-4" />
                ) : (
                  <Bot className="h-4 w-4" />
                )}
              </div>
              <div className="min-w-0 flex-1 space-y-2">
                {turn.role === "user" ? (
                  <p className="whitespace-pre-wrap text-sm leading-relaxed">{turn.text}</p>
                ) : (
                  <Markdown text={turn.text} />
                )}
                {!!turn.sources?.length && (
                  <div className="flex flex-wrap gap-2">
                    {turn.sources.map((s, j) => {
                      const name = s.document_name ?? s.file_name ?? "document"
                      return (
                        <Badge key={j} variant="outline" className="gap-1">
                          <FileText className="h-3 w-3" />
                          {name}
                          {s.page_number != null ? ` · p. ${s.page_number}` : ""}
                        </Badge>
                      )
                    })}
                  </div>
                )}
              </div>
            </div>
          ))}

          {busy && (
            <div className="flex items-center gap-3 text-sm text-muted-foreground">
              <Spinner /> Retrieving your authorized academic data and composing an answer…
            </div>
          )}
          {error && <p className="text-sm text-destructive">{error}</p>}
          <div ref={endRef} />
        </CardContent>
      </Card>

      {/* suggestion chips stay visible after every result so the next
          question is always one tap away */}
      <div className="mb-4 flex flex-wrap gap-2">
        {suggestions.map((s) => (
          <Button
            key={s}
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() => submit(s)}
          >
            {s}
          </Button>
        ))}
      </div>

      {/* input */}
      <Card className="p-4">
        <form
          className="flex items-end gap-3"
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <div className="flex-1">
            <Textarea
              rows={2}
              placeholder={placeholder}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
          </div>
          <div className="flex flex-col gap-2">
            {special && (
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                loading={runSpecial.isPending}
                onClick={() => runSpecial.mutate()}
              >
                <Wand2 className="h-4 w-4" /> {special.label}
              </Button>
            )}
            <Button type="submit" disabled={busy} loading={ask.isPending}>
              <Send className="h-4 w-4" /> Ask
            </Button>
          </div>
        </form>
      </Card>
    </div>
  )
}
