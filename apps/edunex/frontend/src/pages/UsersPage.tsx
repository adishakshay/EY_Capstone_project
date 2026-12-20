import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { KeyRound, Plus, Trash2, UserPlus } from "lucide-react"
import { useAuth } from "@/context/AuthContext"
import { ApiError, api } from "@/lib/api"
import type { ManagedUser, Role } from "@/lib/types"
import {
  Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle,
  Input, Label, Modal, PageHeader, Select, Spinner, Table,
  TBody, TD, TH, THead, TR,
} from "@/components/ui"

const ROLES: Role[] = ["ADMIN", "FACULTY", "STUDENT", "SUPER_ADMIN"]

function roleVariant(role: string): "secondary" | "outline" | "warning" | "default" {
  if (role === "SUPER_ADMIN") return "warning"
  if (role === "ADMIN") return "secondary"
  if (role === "FACULTY") return "outline"
  return "default"
}

export default function UsersPage() {
  const { user: me } = useAuth()
  const availableRoles: Role[] = ROLES
  const queryClient = useQueryClient()
  const [search, setSearch] = useState("")
  const [roleFilter, setRoleFilter] = useState("")
  const [showCreate, setShowCreate] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [receipt, setReceipt] = useState<{
    created: string
    role: string
    display_name: string
    must_change_password: boolean
  } | null>(null)
  const [resetFor, setResetFor] = useState<ManagedUser | null>(null)
  const [resetPassword, setResetPassword] = useState("")
  const [resetError, setResetError] = useState<string | null>(null)
  const [resetDone, setResetDone] = useState<"default" | "custom" | null>(null)
  const [deleteFor, setDeleteFor] = useState<ManagedUser | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const [form, setForm] = useState({
    user_id: "", password: "", role: "STUDENT" as Role,
    student_id: "", faculty_id: "", display_name: "",
  })

  const list = useQuery<{ users: ManagedUser[] }, ApiError>({
    queryKey: ["admin-users", search, roleFilter],
    queryFn: () =>
      api.get(`/admin/users?search=${encodeURIComponent(search)}&role=${roleFilter}`),
  })

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["admin-users"] })

  const create = useMutation<
    { created: string; role: string; display_name: string; must_change_password: boolean },
    ApiError,
    typeof form
  >({
    mutationFn: (body) =>
      api.post("/admin/users", {
        user_id: body.user_id.trim(),
        password: body.password || null,
        role: body.role,
        student_id: body.student_id.trim() || null,
        faculty_id: body.faculty_id.trim() || null,
        display_name: body.display_name.trim() || null,
      }),
    onSuccess: (res) => {
      setShowCreate(false)
      setFormError(null)
      setForm({ user_id: "", password: "", role: "STUDENT", student_id: "", faculty_id: "", display_name: "" })
      setReceipt(res)
      invalidate()
    },
    onError: (err) => setFormError(err.messageText()),
  })

  const reset = useMutation<unknown, ApiError, { user: ManagedUser; password: string }>({
    mutationFn: ({ user, password }) =>
      api.patch(`/admin/users/${user.user_id}`, { password }),
    onSuccess: (_d, vars) => {
      setResetDone(vars.password ? "custom" : "default")
      setResetPassword("")
      invalidate()
    },
    onError: (err) => setResetError(err.messageText()),
  })

  const patch = useMutation<unknown, ApiError, { user_id: string; is_active: boolean }>({
    mutationFn: ({ user_id, is_active }) =>
      api.patch(`/admin/users/${user_id}`, { is_active }),
    onSuccess: invalidate,
  })

  const remove = useMutation<unknown, ApiError, ManagedUser>({
    mutationFn: (u) => api.del(`/admin/users/${u.user_id}`),
    onSuccess: () => {
      setDeleteFor(null)
      setDeleteError(null)
      invalidate()
    },
    onError: (err) => setDeleteError(err.messageText()),
  })

  const users = list.data?.users ?? []
  const canSubmit =
    form.user_id.trim().length >= 3 &&
    (!form.password || form.password.length >= 8) &&
    (form.role !== "STUDENT" || form.student_id.trim()) &&
    (form.role !== "FACULTY" || form.faculty_id.trim())

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <PageHeader
          title="Platform Users"
          description="Manage who can sign in, their role, and their student/faculty link."
        />
        <Button
          onClick={() => {
            setForm({ user_id: "", password: "", role: "STUDENT", student_id: "", faculty_id: "", display_name: "" })
            setFormError(null)
            setShowCreate(true)
          }}
        >
          <UserPlus className="h-4 w-4" /> Create user
        </Button>
      </div>

      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Search</Label>
          <Input
            className="w-64"
            placeholder="User ID…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <Label className="text-xs">Role</Label>
          <Select className="w-44" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
            <option value="">All roles</option>
            {ROLES.map((r) => (
              <option key={r} value={r}>{r.replace("_", " ")}</option>
            ))}
          </Select>
        </div>
      </div>

      <Card className="p-4">
        {list.isLoading ? (
          <div className="flex justify-center py-12"><Spinner /></div>
        ) : list.isError ? (
          <p className="py-8 text-center text-sm text-destructive">{list.error.messageText()}</p>
        ) : !users.length ? (
          <p className="py-8 text-center text-sm text-muted-foreground">No users match.</p>
        ) : (
          <Table>
            <THead>
              <TR>
                <TH>Name</TH>
                <TH>User ID</TH>
                <TH>Role</TH>
                <TH>Student link</TH>
                <TH>Faculty link</TH>
                <TH>Status</TH>
                <TH>Created</TH>
                <TH />
              </TR>
            </THead>
            <TBody>
              {users.map((u) => (
                <TR key={u.user_id}>
                  <TD className="font-medium">{u.display_name || u.user_id}</TD>
                  <TD><span className="font-mono text-xs">{u.user_id}</span></TD>
                  <TD><Badge variant={roleVariant(u.role)}>{u.role.replace("_", " ")}</Badge></TD>
                  <TD>{u.student_id ? <span className="font-mono text-xs">{u.student_id}</span> : "—"}</TD>
                  <TD>{u.faculty_id ? <span className="font-mono text-xs">{u.faculty_id}</span> : "—"}</TD>
                  <TD>
                    <Badge variant={u.is_active ? "success" : "secondary"}>
                      {u.is_active ? "Active" : "Disabled"}
                    </Badge>
                  </TD>
                  <TD>{u.created_at}</TD>
                  <TD>
                    <div className="flex gap-1.5">
                      {u.user_id !== me?.user_id && (
                        <Button
                          size="sm"
                          variant="outline"
                          loading={patch.isPending && patch.variables?.user_id === u.user_id}
                          onClick={() => patch.mutate({ user_id: u.user_id, is_active: !u.is_active })}
                        >
                          {u.is_active ? "Disable" : "Enable"}
                        </Button>
                      )}
                      {u.user_id !== me?.user_id && (
                        <Button
                          size="sm"
                          variant="destructive"
                          onClick={() => { setDeleteFor(u); setDeleteError(null) }}
                        >
                          <Trash2 className="h-3.5 w-3.5" /> Delete
                        </Button>
                      )}
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          setResetFor(u)
                          setResetPassword("")
                          setResetError(null)
                          setResetDone(null)
                        }}
                      >
                        <KeyRound className="h-3.5 w-3.5" /> Reset
                      </Button>
                    </div>
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        )}
      </Card>

      {showCreate && (
        <Modal open={showCreate} onClose={() => { setShowCreate(false); setFormError(null) }}>
          <Card>
            <CardHeader>
              <CardTitle>Create platform user</CardTitle>
              <CardDescription>
                STUDENT users need a student_id link; FACULTY users need a faculty_id link.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="flex flex-col gap-1">
                  <Label>User ID</Label>
                  <Input
                    name="new-user-id"
                    autoComplete="off"
                    value={form.user_id}
                    placeholder="e.g. alice@university.edu"
                    onChange={(e) => setForm({ ...form, user_id: e.target.value })}
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <Label>Password (optional)</Label>
                  <Input
                    type="password"
                    name="new-password"
                    autoComplete="new-password"
                    value={form.password}
                    placeholder="Blank = default password"
                    onChange={(e) => setForm({ ...form, password: e.target.value })}
                  />
                  <p className="text-xs text-muted-foreground">
                    Leave blank to use the default — Student&lt;ID&gt;@1234 / Faculty&lt;ID&gt;@1234 /
                    Admin&lt;ID&gt;@1234. The user must change it after signing in.
                  </p>
                </div>
                <div className="flex flex-col gap-1">
                  <Label>Display name</Label>
                  <Input
                    name="new-display-name"
                    autoComplete="off"
                    value={form.display_name}
                    placeholder="e.g. Anaya Reddy"
                    onChange={(e) => setForm({ ...form, display_name: e.target.value })}
                  />
                </div>
                <div className="flex flex-col gap-1">
                  <Label>Role</Label>
                  <Select
                    value={form.role}
                    onChange={(e) => setForm({ ...form, role: e.target.value as Role })}
                  >
                    {availableRoles.map((r) => (
                      <option key={r} value={r}>{r.replace("_", " ")}</option>
                    ))}
                  </Select>
                </div>
                {form.role === "STUDENT" ? (
                  <div className="flex flex-col gap-1">
                    <Label>Student ID link</Label>
                    <Input
                      name="new-student-id"
                      autoComplete="off"
                      value={form.student_id}
                      placeholder="e.g. STU001"
                      onChange={(e) => setForm({ ...form, student_id: e.target.value })}
                    />
                  </div>
                ) : form.role === "FACULTY" ? (
                  <div className="flex flex-col gap-1">
                    <Label>Faculty ID link</Label>
                    <Input
                      name="new-faculty-id"
                      autoComplete="off"
                      value={form.faculty_id}
                      placeholder="e.g. FAC001"
                      onChange={(e) => setForm({ ...form, faculty_id: e.target.value })}
                    />
                  </div>
                ) : null}
              </div>
              {formError && <p className="text-sm text-destructive">{formError}</p>}
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => { setShowCreate(false); setFormError(null) }}>Cancel</Button>
                <Button
                  loading={create.isPending}
                  disabled={!canSubmit}
                  onClick={() => create.mutate(form)}
                >
                  <Plus className="h-4 w-4" /> Create
                </Button>
              </div>
            </CardContent>
          </Card>
        </Modal>
      )}

      {receipt && (
        <Modal open={!!receipt} onClose={() => setReceipt(null)}>
          <Card>
            <CardHeader>
              <CardTitle>User created</CardTitle>
              <CardDescription>
                {receipt.display_name} ({receipt.role.replace("_", " ")}) can now sign in.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {receipt.must_change_password ? (
                <div className="rounded-md border bg-muted/50 p-3 text-sm">
                  <p className="mb-1 font-medium">Default password applied</p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    The account follows the documented default scheme (Student&lt;ID&gt;@1234 /
                    Faculty&lt;ID&gt;@1234 / Admin&lt;ID&gt;@1234). It is never displayed here — the user
                    must change it after signing in.
                  </p>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">
                  A custom password was set. The user can change it any time from My Account.
                </p>
              )}
              <div className="flex justify-end">
                <Button onClick={() => setReceipt(null)}>Done</Button>
              </div>
            </CardContent>
          </Card>
        </Modal>
      )}

      {resetFor && (
        <Modal open={!!resetFor} onClose={() => setResetFor(null)}>
          <Card>
            <CardHeader>
              <CardTitle>Reset password — {resetFor.display_name || resetFor.user_id}</CardTitle>
              <CardDescription>Leave blank to reset to the default password.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex flex-col gap-1">
                <Label>New password (optional, min 8)</Label>
                <Input
                  type="text"
                  name="reset-new-password"
                  autoComplete="new-password"
                  value={resetPassword}
                  placeholder="Leave blank to reset to the default password"
                  onChange={(e) => {
                    setResetPassword(e.target.value)
                    setResetDone(null)
                  }}
                />
              </div>
              {resetError && <p className="text-sm text-destructive">{resetError}</p>}
              {resetDone && (
                <div className="rounded-md border bg-muted/50 p-3 text-sm">
                  <p className="mb-1 font-medium">
                    {resetDone === "default" ? "Password reset to the account default" : "Custom password set"}
                  </p>
                  <p className="mt-2 text-xs text-muted-foreground">
                    The password is never displayed. The user must change it at the next sign-in.
                  </p>
                </div>
              )}
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => setResetFor(null)}>Close</Button>
                <Button
                  loading={reset.isPending}
                  onClick={() => {
                    setResetError(null)
                    const pw = resetPassword.trim()
                    if (pw && pw.length < 8) {
                      setResetError("Password must be at least 8 characters.")
                      return
                    }
                    reset.mutate({ user: resetFor, password: pw })
                  }}
                >
                  Reset password
                </Button>
              </div>
            </CardContent>
          </Card>
        </Modal>
      )}

      {deleteFor && (
        <Modal open={!!deleteFor} onClose={() => { setDeleteFor(null); setDeleteError(null) }}>
          <Card>
            <CardHeader>
              <CardTitle>Delete user — {deleteFor.display_name || deleteFor.user_id}</CardTitle>
              <CardDescription>
                Permanently remove the account {deleteFor.user_id} and its sign-in access.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-sm">
                <p className="mb-1 font-medium">This cannot be undone.</p>
                <p className="mt-2 text-xs text-muted-foreground">
                  The account row and password are deleted. Academic records linked to the
                  student/faculty ID are kept. If you only want to block sign-in, cancel and
                  use Disable instead.
                </p>
              </div>
              {deleteError && <p className="text-sm text-destructive">{deleteError}</p>}
              <div className="flex justify-end gap-2">
                <Button variant="outline" onClick={() => { setDeleteFor(null); setDeleteError(null) }}>Cancel</Button>
                <Button
                  variant="destructive"
                  loading={remove.isPending}
                  onClick={() => remove.mutate(deleteFor)}
                >
                  <Trash2 className="h-3.5 w-3.5" /> Delete permanently
                </Button>
              </div>
            </CardContent>
          </Card>
        </Modal>
      )}
    </div>
  )
}