import { useMemo, useState } from "react";
import { api, errorText } from "../api/client";
import { AuditTable } from "../components/AuditTable";
import { EnrollmentAdmin } from "../components/EnrollmentAdmin";
import { Card, CardHead, EmptyState, ErrorState, PageHead, Skeleton, StatusBadge } from "../components/ui";
import { useApi } from "../lib/useApi";
import { useTable } from "../lib/table";
import { NoMatches, SortTh, TableSearch } from "../components/TableTools";
import type { AppUser, Brand, Store, UserRole } from "../lib/types";
import { ROLE_LABEL } from "../lib/types";

export default function TeamAccess() {
  const users = useApi<AppUser[]>("/admin/users");
  const brands = useApi<Brand[]>("/brands");
  const stores = useApi<Store[]>("/stores");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<UserRole>("OPERATOR");
  const [brandId, setBrandId] = useState("");
  const [storeId, setStoreId] = useState("");
  const [issued, setIssued] = useState<{ email: string; password: string } | null>(null);
  const [message, setMessage] = useState("");
  type UserCol = "name" | "role" | "scope" | "status";
  const userAccessors = useMemo(
    () => ({
      name: (u: AppUser) => `${u.full_name} ${u.email}`,
      role: (u: AppUser) => ROLE_LABEL[u.role],
      scope: (u: AppUser) => (u.store_id ? "One store" : u.brand_id ? "One brand" : "Organisation"),
      status: (u: AppUser) => (u.is_active ? "Active" : "Inactive"),
    }),
    [],
  );
  const table = useTable<AppUser, UserCol>(users.data ?? [], userAccessors, { key: "name", dir: "asc" });

  async function invite() {
    setMessage("");
    try {
      const out = await api<{ user: { email: string }; temporary_password: string }>("POST", "/admin/users", {
        email: email.trim(), full_name: fullName.trim(), role,
        brand_id: brandId || null, store_id: storeId || null, salesperson_id: null,
      });
      setIssued({ email: out.user.email, password: out.temporary_password });
      setEmail(""); setFullName("");
      users.retry();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <>
      <PageHead title="Team & Access" sub="Who can sign in, what they can see, and every sensitive action taken." />
      <div className="grid split-2">
        <Card>
          <CardHead title="Users" sub="Admins see the whole organisation. Operations staff see only their permitted brands and stores." />
          {users.loading && <Skeleton />}
          {users.error && <ErrorState message={users.error} onRetry={users.retry} />}
          {users.data && users.data.length === 0 && <EmptyState title="No users yet" body="Invite a team member to get started." />}
          {users.data && users.data.length > 0 && (
            <TableSearch value={table.query} onChange={table.setQuery} label="Search people" shown={table.shown} total={table.total} />
          )}
          {users.data && users.data.length > 0 && table.view.length === 0 && <NoMatches onClear={() => table.setQuery("")} />}
          {table.view.length > 0 && (
            <div className="table-wrap">
              <table className="data">
                <thead><tr>
                  <SortTh col="name" label="Name" sort={table.sort} onSort={table.toggle} />
                  <SortTh col="role" label="Role" sort={table.sort} onSort={table.toggle} />
                  <SortTh col="scope" label="Scope" sort={table.sort} onSort={table.toggle} />
                  <SortTh col="status" label="Status" sort={table.sort} onSort={table.toggle} />
                </tr></thead>
                <tbody>
                  {table.view.map((u) => (
                    <tr key={u.id}>
                      <td><div style={{ fontWeight: 500 }}>{u.full_name}</div><div className="muted small">{u.email}</div></td>
                      <td>{ROLE_LABEL[u.role]}</td>
                      <td className="muted">{u.store_id ? "One store" : u.brand_id ? "One brand" : "Organisation"}</td>
                      <td>{u.is_active ? <StatusBadge tone="ok">Active</StatusBadge> : <StatusBadge tone="neutral">Inactive</StatusBadge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card>
          <CardHead title="Invite a user" sub="Brand admins can invite within their own brand only." />
          <div style={{ display: "grid", gap: 12 }}>
            <label className="small muted">Full name
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </label>
            <label className="small muted">Email
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={email} onChange={(e) => setEmail(e.target.value)} type="email" />
            </label>
            <label className="small muted">Role
              <select className="select" style={{ width: "100%", marginTop: 6 }} value={role} onChange={(e) => setRole(e.target.value as UserRole)}>
                <option value="OPERATOR">{ROLE_LABEL.OPERATOR}</option>
                <option value="STORE_MANAGER">{ROLE_LABEL.STORE_MANAGER}</option>
                <option value="BRAND_ADMIN">{ROLE_LABEL.BRAND_ADMIN}</option>
              </select>
            </label>
            <label className="small muted">Brand
              <select className="select" style={{ width: "100%", marginTop: 6 }} value={brandId} onChange={(e) => setBrandId(e.target.value)}>
                <option value="">Choose a brand</option>
                {(brands.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
            </label>
            {role === "STORE_MANAGER" && (
              <label className="small muted">Store
                <select className="select" style={{ width: "100%", marginTop: 6 }} value={storeId} onChange={(e) => setStoreId(e.target.value)}>
                  <option value="">Choose a store</option>
                  {(stores.data ?? []).filter((s) => !brandId || s.brand_id === brandId).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </label>
            )}
            <button className="btn primary" onClick={invite} disabled={!email.includes("@") || !fullName.trim()}>Invite user</button>
            {issued && (
              <div className="notice" role="status">
                <strong>Temporary password for {issued.email}:</strong> <code className="tabular">{issued.password}</code>. Shown once.
              </div>
            )}
            {message && <p role="alert" className="muted small">{message}</p>}
          </div>
        </Card>
      </div>

      <div style={{ marginTop: 16 }}>
        <EnrollmentAdmin />
      </div>
      <div style={{ marginTop: 16 }}>
        <AuditTable />
      </div>
    </>
  );
}
