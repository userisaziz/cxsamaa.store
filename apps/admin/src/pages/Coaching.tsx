import { useMemo } from "react";
import { Card, CardHead, DemoNotice, PageHead, StatusBadge } from "../components/ui";
import { DEMO_COACHING } from "../data/demo";
import { useTable } from "../lib/table";
import { NoMatches, SortTh, TableSearch } from "../components/TableTools";

export default function Coaching({ onOpenInteraction }: { onOpenInteraction: (id: string) => void }) {
  type CoachCol = "salesperson" | "store" | "opportunity" | "progress" | "status";
  const accessors = useMemo(
    () => ({
      salesperson: (c: (typeof DEMO_COACHING)[number]) => c.salesperson,
      store: (c: (typeof DEMO_COACHING)[number]) => c.store,
      opportunity: (c: (typeof DEMO_COACHING)[number]) => c.opportunity,
      progress: (c: (typeof DEMO_COACHING)[number]) => c.progress,
      status: (c: (typeof DEMO_COACHING)[number]) => c.status,
    }),
    [],
  );
  const table = useTable<(typeof DEMO_COACHING)[number], CoachCol>(DEMO_COACHING, accessors, { key: "salesperson", dir: "asc" });
  return (
    <>
      <PageHead title="Coaching" sub="Specific behaviours to practise, grouped by salesperson, each with the moment it was observed." />
      <DemoNotice what="Coaching opportunities and progress" />
      <Card style={{ marginTop: 16 }}>
        <CardHead title="Opportunities" sub="Observed behaviour and a recommended action. No judgement about personality or intent." />
        <TableSearch value={table.query} onChange={table.setQuery} label="Search coaching" shown={table.shown} total={table.total} />
        {table.view.length === 0 && <NoMatches onClear={() => table.setQuery("")} />}
        <div className="table-wrap"><table className="data">
          <thead><tr>
            <SortTh col="salesperson" label="Salesperson" sort={table.sort} onSort={table.toggle} />
            <SortTh col="store" label="Store" sort={table.sort} onSort={table.toggle} />
            <SortTh col="opportunity" label="Recommended action" sort={table.sort} onSort={table.toggle} />
            <th scope="col">Evidence</th>
            <SortTh col="progress" label="Progress" sort={table.sort} onSort={table.toggle} />
          </tr></thead>
          <tbody>{table.view.map((c) => (
            <tr key={c.salesperson + c.opportunity}>
              <td style={{ fontWeight: 500 }}>{c.salesperson}</td>
              <td className="muted">{c.store}</td>
              <td>{c.opportunity}</td>
              <td><button className="row-link" onClick={() => onOpenInteraction(c.evidence.split(" ·")[0])}>{c.evidence}</button></td>
              <td style={{ minWidth: 160 }}>
                <div role="progressbar" aria-valuenow={c.progress} aria-valuemin={0} aria-valuemax={100} aria-label={`${c.salesperson} progress`}
                  className="progress">
                  <div className="progress-bar" style={{ width: `${c.progress}%` }} />
                </div>
                <div className="small muted" style={{ marginTop: 6 }}><StatusBadge tone={c.status === "Done" ? "ok" : c.status === "Open" ? "warn" : "neutral"}>{c.status}</StatusBadge></div>
              </td>
            </tr>))}</tbody>
        </table></div>
      </Card>
    </>
  );
}
