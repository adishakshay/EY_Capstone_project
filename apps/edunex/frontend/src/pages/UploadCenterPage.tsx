import { useRef, useState } from "react"
import { useMutation } from "@tanstack/react-query"
import { Download, FileUp, FileWarning } from "lucide-react"
import { SubmissionReceipt } from "@/components/SubmissionReceipt"
import {
  Button, Card, CardContent, CardDescription, CardHeader, CardTitle,
  Label, PageHeader, Select,
} from "@/components/ui"
import { ApiError, api, type IngestionResult } from "@/lib/api"
import { DATASETS, type DatasetName } from "@/lib/types"

export default function UploadCenterPage() {
  const [dataset, setDataset] = useState<DatasetName>("students")
  const [file, setFile] = useState<File | null>(null)
  const [dragOver, setDragOver] = useState(false)
  const [receipt, setReceipt] = useState<IngestionResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const upload = useMutation<IngestionResult, ApiError, void>({
    mutationFn: () => {
      const form = new FormData()
      form.append("dataset", dataset)
      if (file) form.append("file", file)
      return api.upload("/ingestion/upload", form)
    },
    onSuccess: (result) => {
      setReceipt(result)
      setError(null)
    },
    onError: (err) => setError(err.messageText()),
  })

  function pickFile(f: File | null) {
    setFile(f)
    setError(f && !f.name.toLowerCase().endsWith(".csv") ? "Only CSV files are accepted." : null)
  }

  return (
    <div className="mx-auto max-w-2xl">
      <PageHeader
        title="CSV Upload Center"
        description="Bulk-load any of the 12 datasets. Rows are schema-validated instantly, landed in the raw volume, and processed by the medallion pipeline — duplicates against existing keys are skipped."
      />

      <Card className="mb-6">
        <CardHeader>
          <CardTitle>Upload a dataset CSV</CardTitle>
          <CardDescription>Max 20 MB. The first row must be the header.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-col gap-1">
            <Label>Dataset</Label>
            <Select value={dataset} onChange={(e) => setDataset(e.target.value as DatasetName)}>
              {DATASETS.map((d) => (
                <option key={d} value={d}>{d.replace(/_/g, " ")}</option>
              ))}
            </Select>
          </div>

          <div
            role="button"
            tabIndex={0}
            className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed p-10 text-center transition-colors ${
              dragOver ? "border-primary bg-primary/5" : "border-muted-foreground/25"
            }`}
            onClick={() => inputRef.current?.click()}
            onKeyDown={(e) => e.key === "Enter" && inputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault()
              setDragOver(true)
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(e) => {
              e.preventDefault()
              setDragOver(false)
              pickFile(e.dataTransfer.files?.[0] ?? null)
            }}
          >
            <FileUp className="h-8 w-8 text-muted-foreground" />
            <p className="text-sm font-medium">
              {file ? file.name : "Drop a CSV here, or click to browse"}
            </p>
            <p className="text-xs text-muted-foreground">
              {file ? `${(file.size / 1024).toFixed(1)} KB — click to replace` : "Validated before anything is written"}
            </p>
          </div>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
          />

          {error && (
            <div className="flex items-center gap-2 rounded-lg border border-destructive/40 bg-destructive/10 p-3 text-sm text-destructive">
              <FileWarning className="h-4 w-4 shrink-0" /> {error}
            </div>
          )}

          <Button
            className="w-full"
            disabled={!file || !!error}
            loading={upload.isPending}
            onClick={() => upload.mutate()}
          >
            Validate & upload
          </Button>
        </CardContent>
      </Card>

      {receipt && (
        <div className="space-y-3">
          <SubmissionReceipt receipt={receipt} />
          {(receipt.errors?.length || receipt.duplicates?.length) && (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                const token = localStorage.getItem("edunex_token")
                fetch(`/api/ingestion/${receipt.batch_id}/errors`, {
                  headers: token ? { Authorization: `Bearer ${token}`, "X-Edunex-Token": token } : {}
                })
                  .then((r) => r.blob())
                  .then((blob) => {
                    const url = URL.createObjectURL(blob)
                    const a = document.createElement("a")
                    a.href = url
                    a.download = `ingestion_errors_${receipt.batch_id}.csv`
                    a.click()
                    URL.revokeObjectURL(url)
                  })
              }}
            >
              <Download className="h-4 w-4" /> Download error report (CSV)
            </Button>
          )}
        </div>
      )}
    </div>
  )
}