import { useMutation, useQueryClient } from "@tanstack/react-query"
import { AlertTriangle, CheckCircle2, Clock, Loader2, RotateCcw } from "lucide-react"
import { api, type IngestionResult } from "@/lib/api"
import { useBatchStatus } from "@/hooks/useBatchStatus"
import { Badge, Button } from "@/components/ui"

/**
 * Submission receipt — the async-acknowledgement UX for every write form.
 *
 * Phase 1 (immediate): "Accepted" — the backend validated the submission and
 *   recorded the append-only batch; the medallion pipeline is processing.
 * Phase 2 (polled via useBatchStatus): "Processed — analytics refreshed",
 *   or "Failed" with an admin retry action.
 */
export function SubmissionReceipt({ receipt }: { receipt: IngestionResult }) {
  const { data: batch } = useBatchStatus(receipt.batch_id)
  const queryClient = useQueryClient()

  const retry = useMutation({
    mutationFn: () => api.post(`/ingestion/${receipt.batch_id}/retry`),
    onSuccess: () =>
      queryClient.invalidateQueries({
        queryKey: ["ingestion-status", receipt.batch_id],
      }),
  })

  if (!receipt.batch_id) {
    // All rows rejected before landing — nothing is being processed.
    return (
      <div className="flex items-start gap-3 rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-destructive" />
        <div className="whitespace-pre-wrap">{receipt.message}</div>
      </div>
    )
  }

  const status = batch?.status ?? receipt.status
  const rowsValid = receipt.rows_valid
  const rowsRejected = receipt.rows_rejected

  return (
    <div className="space-y-3">
      {status === "Completed" && (
        <div className="flex items-start gap-3 rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-4 text-sm">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-500" />
          <div>
            <p className="font-medium text-emerald-400">
              Processed — analytics refreshed
            </p>
            <p className="text-muted-foreground">
              {rowsValid} record{rowsValid === 1 ? "" : "s"} completed the Bronze → Silver →
              Gold pipeline and is now included in dashboards and analytics.
            </p>
          </div>
        </div>
      )}

      {status === "Failed" && (
        <div className="flex items-start gap-3 rounded-lg border border-destructive/40 bg-destructive/10 p-4 text-sm">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-destructive" />
          <div className="flex-1">
            <p className="font-medium text-destructive">Processing failed</p>
            <p className="text-muted-foreground">
              The batch was stored safely in the raw-data landing layer.
              {batch?.error_detail ? ` ${batch.error_detail}` : ""}
            </p>
            <Button
              size="sm"
              variant="outline"
              className="mt-2"
              loading={retry.isPending}
              onClick={() => retry.mutate()}
            >
              <RotateCcw className="h-3 w-3" /> Retry processing
            </Button>
          </div>
        </div>
      )}

      {status !== "Completed" && status !== "Failed" && (
        <div className="flex items-start gap-3 rounded-lg border border-primary/40 bg-primary/10 p-4 text-sm">
          {status === "Queued" ? (
            <Clock className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
          ) : (
            <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-primary" />
          )}
          <div className="flex-1">
            <p className="font-medium text-primary">
              {status === "Queued"
                ? "Accepted — queued for processing"
                : "Accepted — processing through the data pipeline"}
            </p>
            <p className="text-muted-foreground">
              {rowsValid} record{rowsValid === 1 ? "" : "s"} validated and recorded.
              {rowsRejected > 0 ? ` ${rowsRejected} rejected.` : ""} The Bronze → Silver → Gold
              pipeline is running; analytics will refresh automatically. You can safely
              continue working — this page updates itself.
            </p>
          </div>
          <Badge variant="secondary">batch {receipt.batch_id.slice(0, 8)}</Badge>
        </div>
      )}

      {(receipt.errors?.length ?? 0) > 0 && (
        <div className="rounded-lg border p-4 text-sm">
          <p className="mb-2 font-medium">Rejected rows ({receipt.errors!.length})</p>
          <ul className="max-h-40 space-y-1 overflow-auto text-xs text-muted-foreground">
            {receipt.errors!.map((e) => (
              <li key={e.row}>
                <span className="font-mono">row {e.row}</span> — {e.error}
              </li>
            ))}
          </ul>
        </div>
      )}

      {(receipt.duplicates?.length ?? 0) > 0 && (
        <div className="rounded-lg border p-4 text-sm">
          <p className="mb-2 font-medium">Skipped duplicates ({receipt.duplicates!.length})</p>
          <ul className="max-h-40 space-y-1 overflow-auto text-xs text-muted-foreground">
            {receipt.duplicates!.map((d, i) => (
              <li key={i}>
                <span className="font-mono">{d.key}</span> — {d.reason}
              </li>
            ))}
          </ul>
        </div>
      )}

      {(receipt.skipped?.length ?? 0) > 0 && (
        <div className="rounded-lg border p-4 text-sm">
          <p className="mb-2 font-medium">Skipped students ({receipt.skipped!.length})</p>
          <ul className="max-h-40 space-y-1 overflow-auto text-xs text-muted-foreground">
            {receipt.skipped!.map((s, i) => (
              <li key={i}>
                <span className="font-mono">{s.student_id}</span> — {s.reason}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}