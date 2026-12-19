import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { PlayCircle, RefreshCw } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api } from "@/lib/api"
import type { PipelineRun } from "@/lib/types"
import {
  Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle,
  PageHeader, Spinner, Table, TBody, TD, TH, THead, TR,
} from "@/components/ui"

type DqRow = {
  table_name: string
  rows_processed: number
  null_cells: number
  exact_duplicate_rows: number
  duplicate_business_keys: number
}

type BatchSummary = { status: string; batches: number; rows_validated: number }

type PipelineStatus = {
  pipeline: { job_id: number; name: string; stages: string[]; runs: PipelineRun[] }
  data_quality: DqRow[]
  ingestion_batches: BatchSummary[]
}

function runVariant(run: PipelineRun): "success" | "destructive" | "warning" | "secondary" {
  if (run.state === "RUNNING" || run.result_state === "RUNNING") return "warning"
  if (run.result_state === "SUCCESS") return "success"
  if (run.result_state === "FAILED" || run.result_state === "ERROR") return "destructive"
  return "secondary"
}

export default function PipelinePage() {
  const { can } = useAuth()
  const queryClient = useQueryClient()

  const status = useQuery<PipelineStatus, ApiError>({
    queryKey: ["pipeline-status"],
    queryFn: () => api.get("/pipelines/status"),
    refetchInterval: 20_000,
  })

  const trigger = useMutation<{ job_id: number; run_id: number; status: string }, ApiError, void>({
    mutationFn: () => api.post("/pipelines/trigger"),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["pipeline-status"] }),
  })

  const s = status.data

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title="Data Pipeline"
          description="The Bronze → Silver → Gold medallion pipeline that processes every ingested batch."
        />
        {can("pipeline:trigger") && (
          <Button loading={trigger.isPending} onClick={() => trigger.mutate()}>
            <PlayCircle className="h-4 w-4" />
            {trigger.isSuccess ? `Run ${trigger.data.run_id} triggered` : "Run pipeline now"}
          </Button>
        )}
      </div>

      {status.isLoading ? (
        <div className="flex justify-center py-16"><Spinner /></div>
      ) : status.isError ? (
        <p className="py-8 text-center text-sm text-destructive">{status.error.messageText()}</p>
      ) : s ? (
        <div className="space-y-6">
          <div className="flex flex-wrap gap-2">
            {s.pipeline.stages.map((stage) => (
              <Badge key={stage} variant="secondary">{stage.replace(/_/g, " ")}</Badge>
            ))}
            <Badge variant="outline">job {s.pipeline.job_id}</Badge>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Recent runs</CardTitle>
              <CardDescription>
                Latest 10 executions of {s.pipeline.name.replace(/_/g, " ")}.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {!s.pipeline.runs.length ? (
                <p className="py-6 text-center text-sm text-muted-foreground">
                  No runs recorded yet.
                </p>
              ) : (
                <Table>
                  <THead>
                    <TR>
                      <TH>Run</TH>
                      <TH>State</TH>
                      <TH>Result</TH>
                      <TH>Started</TH>
                      <TH>Duration</TH>
                      <TH>Triggered by</TH>
                    </TR>
                  </THead>
                  <TBody>
                    {s.pipeline.runs.map((r) => (
                      <TR key={r.run_id}>
                        <TD><span className="font-mono text-xs">{r.run_id}</span></TD>
                        <TD><Badge variant={runVariant(r)}>{r.state}</Badge></TD>
                        <TD>{r.result_state ?? "—"}</TD>
                        <TD>{r.start_time ?? "—"}</TD>
                        <TD>{r.duration_ms != null ? `${(r.duration_ms / 1000).toFixed(0)}s` : "—"}</TD>
                        <TD><span className="font-mono text-xs">{r.triggered_by}</span></TD>
                      </TR>
                    ))}
                  </TBody>
                </Table>
              )}
            </CardContent>
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Bronze data quality</CardTitle>
                <CardDescription>Nulls and duplicates caught per table at ingestion.</CardDescription>
              </CardHeader>
              <CardContent>
                {!s.data_quality.length ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    No data-quality summary available yet.
                  </p>
                ) : (
                  <Table>
                    <THead>
                      <TR>
                        <TH>Table</TH>
                        <TH>Rows</TH>
                        <TH>Nulls</TH>
                        <TH>Dup rows</TH>
                        <TH>Dup keys</TH>
                      </TR>
                    </THead>
                    <TBody>
                      {s.data_quality.map((q) => (
                        <TR key={q.table_name}>
                          <TD>{q.table_name}</TD>
                          <TD>{q.rows_processed}</TD>
                          <TD>{q.null_cells ? <span className="text-warning">{q.null_cells}</span> : 0}</TD>
                          <TD>{q.exact_duplicate_rows}</TD>
                          <TD>{q.duplicate_business_keys}</TD>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>App ingestion batches</CardTitle>
                <CardDescription>Batch counts by current status.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {!s.ingestion_batches.length ? (
                  <p className="py-6 text-center text-sm text-muted-foreground">
                    No batches submitted yet.
                  </p>
                ) : (
                  s.ingestion_batches.map((b) => (
                    <div key={b.status} className="flex items-center justify-between rounded-lg border p-3">
                      <div>
                        <p className="text-sm font-medium">{b.status}</p>
                        <p className="text-xs text-muted-foreground">
                          {b.batches} batch{b.batches === 1 ? "" : "es"} · {b.rows_validated} validated rows
                        </p>
                      </div>
                      <Badge
                        variant={
                          b.status === "Completed" ? "success"
                            : b.status === "Failed" ? "destructive"
                            : "warning"
                        }
                      >
                        {b.batches}
                      </Badge>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      ) : (
        <div className="flex justify-center py-16">
          <Button variant="outline" onClick={() => status.refetch()}>
            <RefreshCw className="h-4 w-4" /> Retry
          </Button>
        </div>
      )}
    </div>
  )
}