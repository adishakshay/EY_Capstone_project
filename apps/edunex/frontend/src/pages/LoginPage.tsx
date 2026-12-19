import { useEffect, useState } from "react"
import { useForm } from "react-hook-form"
import { zodResolver } from "@hookform/resolvers/zod"
import { Navigate, useNavigate } from "react-router-dom"
import { z } from "zod"
import { GraduationCap } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError } from "@/lib/api"
import { cn } from "@/lib/utils"
import { Button, Card, Input, Label } from "@/components/ui"

const schema = z.object({
  userId: z.string().min(1, "User ID is required"),
  password: z.string().min(1, "Password is required"),
})

type FormValues = z.infer<typeof schema>

const LOGIN_ROLES = [
  { id: "STUDENT", label: "Student" },
  { id: "FACULTY", label: "Faculty" },
  { id: "ADMIN", label: "Admin" },
] as const

// Demo accounts prefilled per selected role — the starting login point.
const DEMO_CREDENTIALS: Record<string, { userId: string; password: string }> = {
  STUDENT: { userId: "student001@edunex.com", password: "Student@1234" },
  FACULTY: { userId: "faculty1@edunex.com", password: "Faculty@1234" },
  ADMIN: { userId: "admin@edunex.com", password: "Admin@1234" },
}

export default function LoginPage() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const [role, setRole] = useState<string>("STUDENT")

  const {
    register,
    handleSubmit,
    setError,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: DEMO_CREDENTIALS.STUDENT,
  })

  // Already signed in -> straight to the portal.
  useEffect(() => {
    if (!loading && user) navigate("/", { replace: true })
  }, [loading, user, navigate])

  async function onSubmit(values: FormValues) {
    try {
      await login(values.userId, values.password, role)
      navigate("/", { replace: true })
    } catch (err) {
      const message =
        err instanceof ApiError
          ? err.status === 429
            ? "Too many failed attempts. Please wait a few minutes and try again."
            : err.messageText()
          : "Login failed. Please try again."
      setError("password", { message })
    }
  }

  if (!loading && user) return <Navigate to="/" replace />

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-sm">
        <div className="flex flex-col items-center gap-3 p-8">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-primary text-xl font-bold text-primary-foreground">
            E
          </div>
          <div className="text-center">
            <h1 className="text-xl font-bold tracking-tight">EDUNEX</h1>
            <p className="text-sm text-muted-foreground">
              AI-Powered Smart Education Platform
            </p>
          </div>
        </div>

        <form className="flex flex-col gap-4 px-8 pb-8" onSubmit={handleSubmit(onSubmit)} noValidate>
          <div className="flex flex-col gap-2">
            <Label>Login as</Label>
            <div className="grid grid-cols-3 gap-2">
              {LOGIN_ROLES.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => {
                    setRole(r.id)
                    setValue("userId", DEMO_CREDENTIALS[r.id].userId)
                    setValue("password", DEMO_CREDENTIALS[r.id].password)
                  }}
                  className={cn(
                    "rounded-md border px-3 py-2 text-sm font-medium transition-colors",
                    role === r.id
                      ? "border-primary bg-primary/15 text-primary"
                      : "text-muted-foreground hover:bg-accent hover:text-foreground",
                  )}
                >
                  {r.label}
                </button>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">
              Demo credentials are prefilled for the selected role — replace them for real logins.
            </p>
            <p className="text-[11px] text-muted-foreground">
              New accounts start with a default password — Student&lt;ID&gt;@1234 /
              Faculty&lt;ID&gt;@1234 / Admin&lt;ID&gt;@1234 — and are asked to change it after signing in.
            </p>
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="userId">User ID</Label>
            <Input
              id="userId"
              autoComplete="username"
              placeholder="e.g. admin@edunex.com"
              {...register("userId")}
            />
            {errors.userId && (
              <p className="text-xs text-destructive">{errors.userId.message}</p>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <Label htmlFor="password">Password</Label>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              placeholder="••••••••"
              {...register("password")}
            />
            {errors.password && (
              <p className="text-xs text-destructive">{errors.password.message}</p>
            )}
          </div>

          <Button type="submit" className="mt-2" loading={isSubmitting}>
            {isSubmitting
              ? "Signing in"
              : `Sign in as ${LOGIN_ROLES.find((r) => r.id === role)?.label ?? ""}`}
          </Button>

          <p className="mt-2 flex items-center justify-center gap-1 text-center text-xs text-muted-foreground">
            <GraduationCap className="h-3 w-3" />
            Secure access — all data stays in your Databricks account
          </p>
        </form>
      </Card>
    </div>
  )
}