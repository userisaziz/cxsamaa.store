import { useMemo } from "react";
import { Card, CardHead, EmptyState, ErrorState, Skeleton } from "./ui";
import { useApi } from "../lib/useApi";
import { useTable } from "../lib/table";
import { NoMatches, SortTh, TableSearch } from "./TableTools";

interface AuditEntry { id: string; actor_id: string | null; action: string; entity: string; entity_id: string | null; payload: Record<string, unknown>; created_at: string }

/** Audit log, most recent first. Live from GET /admin/audit-log. */
export function AuditTable() {
  const audit = useApi<AuditEntry[]>("/admin/audit-log?limit=50");
  type AuditCol = "when" | "action" | "entity" | "reference";
  const accessors = useMemo(
    () => ({
      when: (a: AuditEntry) => a.created_at,
      action: (a: AuditEntry) => a.action,
      entity: (a: AuditEntry) => a.entity,
      reference: (a: AuditEntry) => a.entity_id ?? "",
    }),
    [],
  );
  const table = useTable<AuditEntry, AuditCol>(audit.data ?? [], accessors, { key: "when", dir: "desc" });
  return (
    <Card>
      <CardHead title="Audit log" sub="Sensitive actions, most recent first. Entries cannot be edited." />
      {audit.loading && <Skeleton />}
      {audit.error && <ErrorState message={audit.error} onRetry={audit.retry} />}
      {audit.data && audit.data.length === 0 && <EmptyState title="No audited actions yet" body="Changes to users, settings and recordings appear here." />}
      {audit.data && audit.data.length > 0 && (
        <TableSearch value={table.query} onChange={table.setQuery} label="Search audit log" shown={table.shown} total={table.total} />
      )}
      {audit.data && audit.data.length > 0 && table.view.length === 0 && <NoMatches onClear={() => table.setQuery("")} />}
      {table.view.length > 0 && (
        <div className="table-wrap">
          <table className="data">
            <thead><tr>
              <SortTh col="when" label="When" sort={table.sort} onSort={table.toggle} />
              <SortTh col="action" label="Action" sort={table.sort} onSort={table.toggle} />
              <SortTh col="entity" label="Entity" sort={table.sort} onSort={table.toggle} />
              <SortTh col="reference" label="Reference" sort={table.sort} onSort={table.toggle} />
            </tr></thead>
            <tbody>
              {table.view.map((a) => (
                <tr key={a.id}>
                  <td className="muted tabular">{new Date(a.created_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", dateStyle: "medium", timeStyle: "short" })} IST</td>
                  <td style={{ fontWeight: 500 }}>{a.action.replace(/_/g, " ")}</td>
                  <td>{a.entity.replace(/_/g, " ")}</td>
                  <td className="muted">{a.entity_id ?? "Not recorded"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
