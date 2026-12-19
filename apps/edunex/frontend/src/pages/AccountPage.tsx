import { useState, type FormEvent } from "react"
import { KeyRound, UserRound } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { authApi } from "@/lib/api"
import { Button, Card, Input, Label } from "@/components/ui"

/** Profile + change-password page — available to every signed-in role. */
export default function AccountPage() {
  const { user } = useAuth()
  const [currentPassword, setCurrentPassword] = useState("")
  const [newPassword, setNewPassword] = useState("")
  const [confirm, setConfirm] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)

  const field = (label: string, value: string, set: (v: string) => void, type = "password") => (
    <div className="space-y-1.5">
      <Label>{label}</Label>
      <Input
        type={type}
        value={value}
        onChange={(e) => {
          set(e.target.value)
          setDone(false)
        }}
        autoComplete={type === "password" ? "current-password" : "off"}
      />
    </div>
  )

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setDone(false)
    if (newPassword.length < 8) {
      setError("New password must be at least 8 characters.")
      return
    }
    if (newPassword !== confirm) {
      setError("New password and confirmation do not match.")
      return
    }
    if (newPassword === currentPassword) {
      setError("New password must be different from the current one.")
      return
    }
    setBusy(true)
    try {
      await authApi.changePassword(currentPassword, newPassword)
      setDone(true)
      setCurrentPassword("")
      setNewPassword("")
      setConfirm("")
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change the password.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">My Account</h1>
        <p className="text-sm text-muted-foreground">
          Your profile and password settings.
        </p>
      </div>

      <Card className="p-5">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-full bg-primary/15 text-primary">
            <UserRound className="h-5 w-5" />
          </div>
          <div>
            <div className="font-medium">{user?.display_name || user?.user_id}</div>
            <div className="text-sm text-muted-foreground">{user?.user_id}</div>
          </div>
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
          <div>
            <dt className="text-muted-foreground">Role</dt>
            <dd className="font-medium">{user?.role}</dd>
          </div>
          {user?.student_id && (
            <div>
              <dt className="text-muted-foreground">Student ID</dt>
              <dd className="font-medium">{user.student_id}</dd>
            </div>
          )}
          {user?.faculty_id && (
            <div>
              <dt className="text-muted-foreground">Faculty ID</dt>
              <dd className="font-medium">{user.faculty_id}</dd>
            </div>
          )}
        </dl>
      </Card>

      <Card className="p-5">
        <div className="mb-4 flex items-center gap-2">
          <KeyRound className="h-4 w-4 text-primary" />
          <h2 className="font-semibold">Change Password</h2>
        </div>
        {user?.must_change_password && !done && (
          <div className="mb-4 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-600">
            Your account still uses the default password. Set a new one below.
          </div>
        )}
        <form onSubmit={onSubmit} className="space-y-4">
          {field("Current password", currentPassword, setCurrentPassword)}
          {field("New password (min 8 characters)", newPassword, setNewPassword)}
          {field("Confirm new password", confirm, setConfirm)}
          {error && (
            <p className="text-sm text-destructive">{error}</p>
          )}
          {done && (
            <p className="text-sm text-emerald-600">
              Password changed successfully.
            </p>
          )}
          <Button type="submit" disabled={busy}>
            {busy ? "Saving..." : "Change password"}
          </Button>
        </form>
      </Card>
    </div>
  )
}
