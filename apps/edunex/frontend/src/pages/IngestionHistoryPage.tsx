import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { RefreshCw } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { useBatchStatus } from "@/hooks/useBatchStatus"
import { ApiError, api } from "@/lib/api"
import { DATASETS, type IngestionBatch } from "@/lib/types"
import {
  Badge, Button, Card, Label, PageHeader, Select, Spinner, Table,
  TBody, TD, TH, THead, TR,
} from "@/components/ui"

function BatchStatusBadge({ batch }: { batch: IngestionBatch }) {
  // Poll non-terminal batches so statuses update while the page is open.
  const { data: live } = useBatchStatus(batch.batch_id)
  const status = live?.status ?? batch.status
  const variant =
    status === "Completed" ? "success"
      : status === "Failed" ? "destructive"
      : status === "Processing" || status === "Queued" ? "warning"
      : "secondary"
  return <Badge variant={variant}>{status}</Badge>
}

export default function IngestionHistoryPage() {
  const { can } = useAuth()
  const [dataset, setDataset] = useState("")
  const queryClient = useQueryClient()

  const history = useQuery<{ batches: IngestionBatch[] }, ApiError>({
    queryKey: ["ingestion-history", dataset],
    queryFn: () =>
      api.get(`/ingestion/history?limit=100${dataset ? `&dataset=${dataset}` : ""}`),
    refetchInterval: 15_000,
  })

  const retry = useMutation<{ batch_id: string; status: string; job_run_id?: number }, ApiError, string>({
    mutationFn: (batchId) => api.post(`/ingestion/${batchId}/retry`),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["ingestion-history"] }),
  })

  const batches = history.data?.batches ?? []

  return (
    <div>
      <PageHeader
        title="Ingestion History"
        description="Every batch submitted through the app — uploads and form writes alike. Statuses update live while processing."
      />

      <div className="mb-4 flex items-end gap-3">
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Dataset</Label>
          <Select className="w-56" value={dataset} onChange={(e) => setDataset(e.target.value)}>
            <option value="">All datasets</option>
            {DATASETS.map((d) => (
              <option key={d} value={d}>{d.replace(/_/g, " ")}</option>
            ))}
          </Select>
        </div>
        <Button variant="outline" onClick={() => history.refetch()}>
          <RefreshCw className="h-4 w-4" /> Refresh
        </Button>
      </div>

      <Card className="p-4">
        {history.isLoading ? (
          <div className="flex justify-center py-12"><Spinner /></div>
        ) : history.isError ? (
          <p className="py-8 text-center text-sm text-destructive">{history.error.messageText()}</p>
        ) : !batches.length ? (
          <p className="py-8 text-center text-sm text-muted-foreground">No batches yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <THead>
                <TR>
                  <TH>Batch</TH>
                  <TH>Dataset</TH>
                  <TH>Source</TH>
                  <TH>Status</TH>
                  <TH>Rows</TH>
                  <TH>Rejected</TH>
                  <TH>Created by</TH>
                  <TH>Created at</TH>
                  <TH>Job run</TH>
                  {can("ingestion:retry") && <TH />}
                </TR>
              </THead>
              <TBody>
                {batches.map((b) => (
                  <TR key={b.batch_id}>
                    <TD><span className="font-mono text-xs">{b.batch_id.slice(0, 8)}</span></TD>
                    <TD>{b.dataset.replace(/_/g, " ")}</TD>
                    <TD><span className="max-w-40 truncate text-xs text-muted-foreground">{b.source}</span></TD>
                    <TD><BatchStatusBadge batch={b} /></TD>
                    <TD>{b.rows_valid ?? "—"} / {b.rows_total ?? "—"}</TD>
                    <TD>{b.rows_rejected ? <span className="text-destructive">{b.rows_rejected}</span> : "0"}</TD>
                    <TD><span className="font-mono text-xs">{b.created_by}</span></TD>
                    <TD>{b.created_at}</TD>
                    <TD>{b.job_run_id ? <span className="font-mono text-xs">{b.job_run_id}</span> : "—"}</TD>
                    {can("ingestion:retry") && (
                      <TD>
                        {b.status === "Failed" && (
                          <Button
                            size="sm"
                            variant="outline"
                            loading={retry.isPending && retry.variables === b.batch_id}
                            onClick={() => retry.mutate(b.batch_id)}
                          >
                            Retry
                          </Button>
                        )}
                      </TD>
                    )}
                  </TR>
                ))}
              </TBody>
            </Table>
          </div>
        )}
      </Card>
    </div>
  )
}