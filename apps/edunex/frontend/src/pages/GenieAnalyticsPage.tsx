import { useState } from "react"
import { useMutation } from "@tanstack/react-query"
import { BrainCircuit, Send, Sparkles } from "lucide-react"
import { ApiError, api } from "@/lib/api"
import Markdown from "@/components/Markdown"
import {
  Button, Card, CardContent, PageHeader, Spinner, Textarea,
  Table, TBody, TD, TH, THead, TR,
} from "@/components/ui"

type GenieResponse = {
  answer: string
  sql: string | null
  table: { columns: string[]; rows: (string | number | null)[][] } | null
  conversation_id: string
}

const EXAMPLES = [
  "What is the average exam percentage per course?",
  "Which 10 students have the highest dropout risk?",
  "How does attendance differ by department?",
  "Show course completion rates ranked from best to worst",
  "Which faculty teach the most students?",
]

export default function GenieAnalyticsPage() {
  const [question, setQuestion] = useState("")
  const [history, setHistory] = useState<{ q: string; res: GenieResponse }[]>([])
  const [error, setError] = useState<string | null>(null)

  const ask = useMutation<GenieResponse, ApiError, string>({
    mutationFn: (text) => api.post("/genie/ask", { question: text }),
    onSuccess: (res, text) => {
      setHistory((h) => [...h, { q: text, res }])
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
    setError(null)
    ask.mutate(text)
  }

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="AI Analytics Assistant"
        description="Ask natural-language questions about institutional academic data and get instant answers."
      />

      {ask.isPending && (
        <Card className="mb-4 p-6">
          <div className="flex justify-center py-2">
            <Spinner className="h-7 w-7" />
          </div>
        </Card>
      )}

      {error && (
        <Card className="mb-4 p-4">
          <p className="text-sm text-destructive">{error}</p>
        </Card>
      )}

      <div className="space-y-6">
        {[...history].reverse().map((turn, i) => (
          <Card key={i}>
            <CardContent className="space-y-4 pt-6">
              <div className="flex items-start gap-3">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15">
                  <BrainCircuit className="h-4 w-4 text-primary" />
                </div>
                <p className="text-sm font-medium">{turn.q}</p>
              </div>

              <div className="flex items-start gap-3">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-500/15">
                  <Sparkles className="h-4 w-4 text-emerald-500" />
                </div>
                <div className="min-w-0 flex-1">
                  <Markdown text={turn.res.answer} />
                </div>
              </div>

              {/* result table */}
              {turn.res.table?.rows?.length ? (
                <div className="overflow-x-auto">
                  <Table>
                    <THead>
                      <TR>
                        {turn.res.table.columns.map((c) => (
                          <TH key={c}>{c.replace(/_/g, " ")}</TH>
                        ))}
                      </TR>
                    </THead>
                    <TBody>
                      {turn.res.table.rows.map((row, j) => (
                        <TR key={j}>
                          {row.map((cell, k) => (
                            <TD key={k}>{cell === null ? "—" : String(cell)}</TD>
                          ))}
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </div>
              ) : null}
            </CardContent>
          </Card>
        ))}
      </div>

      {/* suggestion chips stay visible after every result so the next
          question is always one tap away */}
      <div className="mb-4 flex flex-wrap gap-2">
        {EXAMPLES.map((e) => (
          <Button key={e} size="sm" variant="outline" onClick={() => submit(e)} disabled={ask.isPending}>
            {e}
          </Button>
        ))}
      </div>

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
              placeholder="Ask about enrollment, performance, attendance, engagement or risk…"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              disabled={ask.isPending}
            />
          </div>
          <Button type="submit" loading={ask.isPending}>
            <Send className="h-4 w-4" /> Ask
          </Button>
        </form>
        <p className="mt-3 text-xs text-muted-foreground">
          Answers are computed from the institution's gold analytics tables.
        </p>
      </Card>
    </div>
  )
}