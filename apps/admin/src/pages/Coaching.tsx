import { Card, CardHead, DemoNotice, PageHead, StatusBadge } from "../components/ui";
import { DEMO_COACHING } from "../data/demo";

export default function Coaching({ onOpenInteraction }: { onOpenInteraction: (id: string) => void }) {
  return (
    <>
      <PageHead title="Coaching" sub="Specific behaviours to practise, grouped by salesperson, each with the moment it was observed." />
      <DemoNotice what="Coaching opportunities and progress" />
      <Card style={{ marginTop: 16 }}>
        <CardHead title="Opportunities" sub="Observed behaviour and a recommended action. No judgement about personality or intent." />
        <div className="table-wrap"><table className="data">
          <thead><tr><th>Salesperson</th><th>Store</th><th>Recommended action</th><th>Evidence</th><th>Progress</th></tr></thead>
          <tbody>{DEMO_COACHING.map((c) => (
            <tr key={c.salesperson + c.opportunity}>
              <td style={{ fontWeight: 500 }}>{c.salesperson}</td>
              <td className="muted">{c.store}</td>
              <td>{c.opportunity}</td>
              <td><button className="row-link" onClick={() => onOpenInteraction(c.evidence.split(" ·")[0])}>{c.evidence}</button></td>
              <td style={{ minWidth: 160 }}>
                <div role="progressbar" aria-valuenow={c.progress} aria-valuemin={0} aria-valuemax={100} aria-label={`${c.salesperson} progress`}
                  style={{ height: 6, background: "#eef2ef", borderRadius: 999 }}>
                  <div style={{ width: `${c.progress}%`, height: 6, borderRadius: 999, background: "#3b8a65" }} />
                </div>
                <div className="small muted" style={{ marginTop: 6 }}><StatusBadge tone={c.status === "Done" ? "ok" : c.status === "Open" ? "warn" : "neutral"}>{c.status}</StatusBadge></div>
              </td>
            </tr>))}</tbody>
        </table></div>
      </Card>
    </>
  );
}
