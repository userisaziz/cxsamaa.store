import { Download, Search } from "lucide-react";
import { downloadCsv } from "../lib/csv";
import { useMemo, useState } from "react";
import { api, errorText } from "../api/client";
import { Card, CardHead, EmptyState, ErrorState, PageHead, Skeleton } from "../components/ui";
import { useApi } from "../lib/useApi";
import type { Salesperson, Store } from "../lib/types";

export default function Salespeople({ onOpenOnboarding, onOpen }: { onOpenOnboarding: () => void; onOpen: (id: string) => void }) {
  const people = useApi<Salesperson[]>("/salespeople");
  const stores = useApi<Store[]>("/stores");
  const [query, setQuery] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [storeId, setStoreId] = useState("");
  const [device, setDevice] = useState("");
  const [shift, setShift] = useState("");
  const [message, setMessage] = useState("");

  const storeName = useMemo(() => Object.fromEntries((stores.data ?? []).map((s) => [s.id, s.name])), [stores.data]);
  const rows = (people.data ?? []).filter((p) => p.name.toLowerCase().includes(query.trim().toLowerCase()));

  async function create() {
    if (!name.trim() || !storeId) return setMessage("Choose a store and enter a name.");
    try {
      await api("POST", "/salespeople", {
        name: name.trim(), store_id: storeId, email: email.trim() || null,
        device_number: device.trim() || null, shift: shift.trim() || null,
      });
      setName(""); setEmail(""); setDevice(""); setShift("");
      setMessage("Salesperson added.");
      people.retry();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <>
      <PageHead title="Salespeople" sub="The roster for each store, with the device each person records on." actions={<button className="btn" onClick={onOpenOnboarding}>Guided onboarding</button>} />
      <Card>
        <CardHead
          title="Roster"
          sub={people.data ? `${rows.length} shown` : "Loading roster"}
          actions={
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <label className="search" style={{ minWidth: 200 }}>
                <Search size={16} aria-hidden="true" />
                <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by name" aria-label="Search salespeople" />
              </label>
              <button className="btn sm" disabled={rows.length === 0} onClick={() => downloadCsv("salespeople.csv", rows.map((p) => ({ name: p.name, store: storeName[p.store_id] ?? "", shift: p.shift, device: p.device_number, email: p.email })))}>
                <Download size={14} aria-hidden="true" /> Export CSV
              </button>
            </div>
          }
        />
        {people.loading && <Skeleton />}
        {people.error && <ErrorState message={people.error} onRetry={people.retry} />}
        {people.data && rows.length === 0 && <EmptyState title="No salespeople to show" body="Add the first salesperson below." />}
        {rows.length > 0 && (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Name</th><th>Store</th><th>Shift</th><th>Device</th><th>Email</th></tr></thead>
              <tbody>
                {rows.map((p) => (
                  <tr key={p.id}>
                    <td><button className="row-link" onClick={() => onOpen(p.id)}>{p.name}</button></td>
                    <td>{storeName[p.store_id] ?? "—"}</td>
                    <td className="muted">{p.shift ?? "Not set"}</td>
                    <td className="muted">{p.device_number ?? "Not assigned"}</td>
                    <td className="muted">{p.email ?? "No email"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div style={{ marginTop: 16 }} className="grid split-2">
        <Card>
          <CardHead title="Add a salesperson" sub="Voice enrollment is handled in the mobile app, with the person's consent." />
          <div style={{ display: "grid", gap: 12 }}>
            <label className="small muted">Store
              <select className="select" style={{ width: "100%", marginTop: 6 }} value={storeId} onChange={(e) => setStoreId(e.target.value)}>
                <option value="">Choose a store</option>
                {(stores.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
            <label className="small muted">Full name
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="small muted">Email (optional)
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label className="small muted">Shift (optional)
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={shift} onChange={(e) => setShift(e.target.value)} placeholder="Morning, evening" />
            </label>
            <label className="small muted">Device number (optional)
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={device} onChange={(e) => setDevice(e.target.value)} />
            </label>
            <button className="btn primary" onClick={create}>Add salesperson</button>
            {message && <p role="status" className="muted small">{message}</p>}
          </div>
        </Card>
      </div>
    </>
  );
}
