import { useQuery } from "@tanstack/react-query"
import { KeyRound, Settings2, Sparkles, Workflow } from "lucide-react"
import { ApiError, api } from "@/lib/api"
import {
  Badge, Card, CardContent, CardDescription, CardHeader, CardTitle,
  PageHeader, Spinner,
} from "@/components/ui"

type SystemInfo = {
  auth: { jwt_expiry_minutes: number; max_failed_attempts: number; lockout_minutes: number }
  ingestion: { landing_dir: string }
  databricks: {
    warehouse_http_path: string
    pipeline_job_id: number
    genie_space_id: string
    rag_index: string
  }
  ai: { gemini_model: string; gemini_configured: boolean }
}

function Row({ label, value, mono }: { label: string; value: string | number; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b py-2 last:border-0">
      <span className="text-sm text-muted-foreground">{label}</span>
      <span className={`text-sm ${mono ? "font-mono text-xs" : ""}`}>{value}</span>
    </div>
  )
}

export default function SettingsPage() {
  const info = useQuery<SystemInfo, ApiError>({
    queryKey: ["admin-system"],
    queryFn: () => api.get("/admin/system"),
  })

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="System Settings"
        description="Read-only configuration snapshot (secrets are never exposed to the browser)."
      />

      {info.isLoading ? (
        <div className="flex justify-center py-16"><Spinner /></div>
      ) : info.isError ? (
        <p className="py-8 text-center text-sm text-destructive">{info.error.messageText()}</p>
      ) : info.data ? (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <KeyRound className="h-4 w-4" /> Authentication
              </CardTitle>
              <CardDescription>JWT session and login-lockout policy.</CardDescription>
            </CardHeader>
            <CardContent>
              <Row label="JWT expiry (minutes)" value={info.data.auth.jwt_expiry_minutes} />
              <Row label="Max failed attempts" value={info.data.auth.max_failed_attempts} />
              <Row label="Lockout (minutes)" value={info.data.auth.lockout_minutes} />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Workflow className="h-4 w-4" /> Ingestion & Databricks
              </CardTitle>
              <CardDescription>Where batches land and which resources the app uses.</CardDescription>
            </CardHeader>
            <CardContent>
              <Row label="Raw landing directory" value={info.data.ingestion.landing_dir} mono />
              <Row label="SQL warehouse" value={info.data.databricks.warehouse_http_path} mono />
              <Row label="Pipeline job ID" value={info.data.databricks.pipeline_job_id} mono />
              <Row label="Genie space" value={info.data.databricks.genie_space_id} mono />
              <Row label="RAG vector index" value={info.data.databricks.rag_index} mono />
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4" /> AI
              </CardTitle>
              <CardDescription>Gemini generation model for the RAG assistant.</CardDescription>
            </CardHeader>
            <CardContent>
              <Row label="Model" value={info.data.ai.gemini_model} mono />
              <div className="flex items-center justify-between gap-4 py-2">
                <span className="text-sm text-muted-foreground">API key configured</span>
                <Badge variant={info.data.ai.gemini_configured ? "success" : "destructive"}>
                  {info.data.ai.gemini_configured ? "configured" : "missing"}
                </Badge>
              </div>
            </CardContent>
          </Card>

          <p className="flex items-center gap-2 text-xs text-muted-foreground">
            <Settings2 className="h-3 w-3" />
            Configuration is set through environment variables and Databricks secrets — change
            them there, then restart the app.
          </p>
        </div>
      ) : null}
    </div>
  )
}