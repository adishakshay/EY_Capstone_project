import { useState } from "react"
import { useMutation, useQuery } from "@tanstack/react-query"
import { BookOpen, FileText, Send, Sparkles, User } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api, coursesApi } from "@/lib/api"
import Markdown from "@/components/Markdown"
import {
  Badge, Button, Card, CardContent,
  Label, PageHeader, Select, Spinner, Textarea,
} from "@/components/ui"

type AskResponse = {
  answer: string
  sources: {
    document_name?: string
    file_name?: string
    page_number?: number | null
    chunk_id?: string
  }[]
  course_id?: string | null
}

type ChatTurn = {
  role: "user" | "assistant"
  text: string
  sources?: AskResponse["sources"]
}

const SUGGESTIONS = [
  "Summarize the key concepts of the latest chapter",
  "Explain the most difficult topic with an example",
  "What should I revise before the exam?",
  "Give me practice questions with answers",
]

export default function LearningAssistantPage() {
  const { user } = useAuth()
  const [question, setQuestion] = useState("")
  const [courseId, setCourseId] = useState("")
  const [chat, setChat] = useState<ChatTurn[]>([])
  const [error, setError] = useState<string | null>(null)

  // Courses the user may ask about — server-scoped: students see enrolled
  // courses, faculty the courses they teach (enforced again in rag.py).
  const myCourses = useQuery({
    queryKey: ["my-courses"],
    queryFn: () => coursesApi.my(),
  })

  const courses = myCourses.data?.courses ?? []

  const ask = useMutation<AskResponse, ApiError, string>({
    mutationFn: (text) =>
      api.post("/ai/ask", {
        question: text,
        ...(courseId ? { course_id: courseId } : {}),
      }),
    onSuccess: (res, text) => {
      setChat((c) => [
        ...c,
        { role: "user", text },
        { role: "assistant", text: res.answer, sources: res.sources },
      ])
      setQuestion("")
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
    if (user?.role === "STUDENT" && !courseId) {
      setError("Please select a course first — answers are grounded in that course's materials.")
      return
    }
    setError(null)
    ask.mutate(text)
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="AI Learning Assistant"
        description="Ask questions about your course materials — answers are grounded in the approved materials with cited sources."
      />

      <div className="mb-4 flex flex-col gap-1">
        <Label className="text-xs">
          {user?.role === "STUDENT" ? "Course (required)" : "Course context"}
        </Label>
        <Select
          className="w-72"
          value={courseId}
          onChange={(e) => setCourseId(e.target.value)}
        >
          <option value="">
            {user?.role === "STUDENT" ? "Select a course…" : "All my courses"}
          </option>
          {courses.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </Select>
        <p className="text-[11px] text-muted-foreground">
          Only approved materials of your courses are searched — enforced server-side.
        </p>
      </div>

      {/* conversation */}
      <Card className="mb-4">
        <CardContent className="space-y-4 pt-6">
          {!chat.length && !ask.isPending && (
            <div className="flex flex-col items-center gap-3 py-8 text-center">
              <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary/15">
                <Sparkles className="h-6 w-6 text-primary" />
              </div>
              <div>
                <p className="font-medium">Ask anything about your course materials</p>
                <p className="text-sm text-muted-foreground">
                  Answers cite the exact document and page they come from.
                </p>
              </div>
            </div>
          )}

          {chat.map((turn, i) => (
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
                  <BookOpen className="h-4 w-4" />
                )}
              </div>
              <div className="flex-1 space-y-2">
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

          {ask.isPending && (
            <div className="flex items-center gap-3 text-sm text-muted-foreground">
              <Spinner /> Retrieving relevant passages and composing an answer…
            </div>
          )}
          {error && <p className="text-sm text-destructive">{error}</p>}
        </CardContent>
      </Card>

      {/* suggestion chips stay visible after every result so the next
          question is always one tap away */}
      <div className="mb-4 flex flex-wrap gap-2">
        {SUGGESTIONS.map((s) => (
          <Button
            key={s}
            size="sm"
            variant="outline"
            disabled={ask.isPending}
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
              placeholder="Ask a question about your course materials…"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
            />
          </div>
          <Button type="submit" loading={ask.isPending}>
            <Send className="h-4 w-4" /> Ask
          </Button>
        </form>
      </Card>
    </div>
  )
}