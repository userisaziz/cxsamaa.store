import { useMemo } from "react";
import { Card, CardHead, DemoNotice, PageHead, StatusBadge } from "../components/ui";
import { DEMO_DEVICES } from "../data/demo";
import { useTable } from "../lib/table";
import { NoMatches, SortTh, TableSearch } from "../components/TableTools";

const TONE = { Healthy: "ok", Attention: "warn", Offline: "bad" } as const;

const pct = (v: string | number | null | undefined) => (v == null ? -1 : parseFloat(String(v)));

export default function Devices() {
  type DevCol = "device" | "store" | "type" | "battery" | "storage" | "firmware" | "health";
  const accessors = useMemo(
    () => ({
      device: (d: (typeof DEMO_DEVICES)[number]) => d.id,
      store: (d: (typeof DEMO_DEVICES)[number]) => d.store,
      type: (d: (typeof DEMO_DEVICES)[number]) => d.kind,
      battery: (d: (typeof DEMO_DEVICES)[number]) => pct(d.battery),
      storage: (d: (typeof DEMO_DEVICES)[number]) => pct(d.storage),
      firmware: (d: (typeof DEMO_DEVICES)[number]) => d.firmware ?? "",
      health: (d: (typeof DEMO_DEVICES)[number]) => d.state,
    }),
    [],
  );
  const table = useTable<(typeof DEMO_DEVICES)[number], DevCol>(DEMO_DEVICES, accessors, { key: "device", dir: "asc" });
  return (
    <>
      <PageHead title="Devices & Hubs" sub="Recorders and hubs, when each last reported, and whether uploads are keeping up." />
      <DemoNotice what="Device inventory and telemetry" />
      <Card style={{ marginTop: 16 }}>
        <CardHead title="Inventory" sub="A field shows a dash when the device did not report it. Nothing is estimated." />
        <TableSearch value={table.query} onChange={table.setQuery} label="Search devices" shown={table.shown} total={table.total} />
        {table.view.length === 0 && <NoMatches onClear={() => table.setQuery("")} />}
        <div className="table-wrap"><table className="data">
          <thead><tr>
            <SortTh col="device" label="Device" sort={table.sort} onSort={table.toggle} />
            <SortTh col="store" label="Store" sort={table.sort} onSort={table.toggle} />
            <SortTh col="type" label="Type" sort={table.sort} onSort={table.toggle} />
            <th scope="col">Last seen</th><th scope="col">Last upload</th>
            <SortTh col="battery" label="Battery" sort={table.sort} onSort={table.toggle} num />
            <SortTh col="storage" label="Storage" sort={table.sort} onSort={table.toggle} num />
            <SortTh col="firmware" label="Firmware" sort={table.sort} onSort={table.toggle} />
            <SortTh col="health" label="Health" sort={table.sort} onSort={table.toggle} />
          </tr></thead>
          <tbody>{table.view.map((d) => (
            <tr key={d.id}>
              <td style={{ fontWeight: 500 }}>{d.id}</td><td>{d.store}</td><td>{d.kind}</td>
              <td className="muted">{d.lastSeen}</td><td className="muted">{d.lastUpload}</td>
              <td>{d.battery ?? "Not recorded"}</td><td>{d.storage ?? "Not recorded"}</td><td>{d.firmware ?? "Not recorded"}</td>
              <td><StatusBadge tone={TONE[d.state]}>{d.state}</StatusBadge></td>
            </tr>))}</tbody>
        </table></div>
      </Card>
    </>
  );
}
