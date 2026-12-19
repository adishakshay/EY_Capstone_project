import { useQuery } from "@tanstack/react-query"
import { api } from "@/lib/api"
import type { IngestionBatch } from "@/lib/types"

/**
 * Async ingestion status polling (user-confirmed architecture):
 * the API acknowledges a submission immediately; the medallion pipeline
 * (bronze -> DQ -> silver -> gold) finishes later. This hook polls the
 * batch status until it reaches a terminal state.
 */
export function useBatchStatus(batchId: string | null | undefined) {
  return useQuery<IngestionBatch>({
    queryKey: ["ingestion-status", batchId],
    enabled: !!batchId,
    queryFn: () => api.get(`/ingestion/${batchId}/status`),
    refetchInterval: (query) => {
      const status = query.state.data?.status
      // Keep polling while the batch is in flight; stop when terminal.
      if (status === "Completed" || status === "Failed") return false
      return 10_000 // 10s while processing (bronze-silver-gold takes minutes)
    },
    refetchIntervalInBackground: false,
    staleTime: 0,
  })
}

export function isTerminal(status: string | undefined): boolean {
  return status === "Completed" || status === "Failed"
}