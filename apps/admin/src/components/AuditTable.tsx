import { Card, CardHead, EmptyState, ErrorState, Skeleton } from "./ui";
import { useApi } from "../lib/useApi";

interface AuditEntry { id: string; actor_id: string | null; action: string; entity: string; entity_id: string | null; payload: Record<string, unknown>; created_at: string }

/** Audit log, most recent first. Live from GET /admin/audit-log. */
export function AuditTable() {
  const audit = useApi<AuditEntry[]>("/admin/audit-log?limit=50");
  return (
    <Card>
      <CardHead title="Audit log" sub="Sensitive actions, most recent first. Entries cannot be edited." />
      {audit.loading && <Skeleton />}
      {audit.error && <ErrorState message={audit.error} onRetry={audit.retry} />}
      {audit.data && audit.data.length === 0 && <EmptyState title="No audited actions yet" body="Changes to users, settings and recordings appear here." />}
      {audit.data && audit.data.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>When</th><th>Action</th><th>Entity</th><th>Reference</th></tr></thead>
            <tbody>
              {audit.data.map((a) => (
                <tr key={a.id}>
                  <td className="muted tabular">{new Date(a.created_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" })} IST</td>
                  <td style={{ fontWeight: 500 }}>{a.action.replace(/_/g, " ")}</td>
                  <td>{a.entity.replace(/_/g, " ")}</td>
                  <td className="muted">{a.entity_id ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
