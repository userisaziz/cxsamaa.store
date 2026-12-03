import { Card, CardHead, DemoNotice, PageHead, StatusBadge } from "../components/ui";
import { DEMO_DEVICES } from "../data/demo";

const TONE = { Healthy: "ok", Attention: "warn", Offline: "bad" } as const;

export default function Devices() {
  return (
    <>
      <PageHead title="Devices & Hubs" sub="Recorders and hubs, when each last reported, and whether uploads are keeping up." />
      <DemoNotice what="Device inventory and telemetry" />
      <Card style={{ marginTop: 16 }}>
        <CardHead title="Inventory" sub="A field shows a dash when the device did not report it. Nothing is estimated." />
        <div className="table-wrap"><table className="data">
          <thead><tr><th>Device</th><th>Store</th><th>Type</th><th>Last seen</th><th>Last upload</th><th>Battery</th><th>Storage</th><th>Firmware</th><th>Health</th></tr></thead>
          <tbody>{DEMO_DEVICES.map((d) => (
            <tr key={d.id}>
              <td style={{ fontWeight: 500 }}>{d.id}</td><td>{d.store}</td><td>{d.kind}</td>
              <td className="muted">{d.lastSeen}</td><td className="muted">{d.lastUpload}</td>
              <td>{d.battery ?? "—"}</td><td>{d.storage ?? "—"}</td><td>{d.firmware ?? "—"}</td>
              <td><StatusBadge tone={TONE[d.state]}>{d.state}</StatusBadge></td>
            </tr>))}</tbody>
        </table></div>
      </Card>
    </>
  );
}
