import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api } from "@/lib/api"
import type { AuditEntry } from "@/lib/types"
import {
  Badge, Card, Input, Label, PageHeader, Spinner, Table,
  TBody, TD, TH, THead, TR,
} from "@/components/ui"

export default function AuditPage() {
  const { user } = useAuth()
  const [action, setAction] = useState("")
  const [limit, setLimit] = useState("100")

  const trail = useQuery<{ entries: AuditEntry[] }, ApiError>({
    queryKey: ["admin-audit", action, limit],
    queryFn: () =>
      api.get(`/admin/audit?action=${encodeURIComponent(action)}&limit=${limit}`),
    refetchInterval: 30_000,
  })

  const entries = trail.data?.entries ?? []

  return (
    <div>
      <PageHeader
        title="Audit Trail"
        description={
          user?.role === "SUPER_ADMIN"
            ? "Recent actions across the platform (Super Admin sees every entry)."
            : "Recent actions across the platform."
        }
      />

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Action contains</Label>
          <Input
            className="w-64"
            placeholder="e.g. users:, ingestion:, pipeline:"
            value={action}
            onChange={(e) => setAction(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Limit</Label>
          <Input
            type="number"
            className="w-24"
            value={limit}
            min={1}
            max={500}
            onChange={(e) => setLimit(e.target.value || "100")}
          />
        </div>
      </div>

      <Card className="p-4">
        {trail.isLoading ? (
          <div className="flex justify-center py-12"><Spinner /></div>
        ) : trail.isError ? (
          <p className="py-8 text-center text-sm text-destructive">{trail.error.messageText()}</p>
        ) : !entries.length ? (
          <p className="py-8 text-center text-sm text-muted-foreground">No audit entries match.</p>
        ) : (
          <div className="overflow-x-auto">
            <Table>
              <THead>
                <TR>
                  <TH>Time</TH>
                  <TH>User</TH>
                  <TH>Role</TH>
                  <TH>Action</TH>
                  <TH>Resource</TH>
                  <TH>Allowed</TH>
                  <TH>Detail</TH>
                </TR>
              </THead>
              <TBody>
                {entries.map((e, i) => (
                  <TR key={i}>
                    <TD><span className="whitespace-nowrap text-xs">{e.created_at}</span></TD>
                    <TD><span className="font-mono text-xs">{e.user_id}</span></TD>
                    <TD><Badge variant="secondary">{e.role.replace("_", " ")}</Badge></TD>
                    <TD><span className="font-mono text-xs">{e.action}</span></TD>
                    <TD>{e.resource || "—"}</TD>
                    <TD>
                      <Badge variant={e.allowed ? "success" : "destructive"}>
                        {e.allowed ? "allowed" : "denied"}
                      </Badge>
                    </TD>
                    <TD><span className="max-w-64 truncate text-xs text-muted-foreground">{e.detail}</span></TD>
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