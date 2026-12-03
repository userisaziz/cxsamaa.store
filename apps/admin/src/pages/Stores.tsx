import { Download, Search } from "lucide-react";
import { downloadCsv } from "../lib/csv";
import { useMemo, useState } from "react";
import { api, errorText } from "../api/client";
import { Card, CardHead, EmptyState, ErrorState, PageHead, Skeleton, StatusBadge } from "../components/ui";
import { useApi } from "../lib/useApi";
import type { Brand, Salesperson, Store } from "../lib/types";

export default function Stores({ onOpenOnboarding, onOpen }: { onOpenOnboarding: () => void; onOpen: (id: string) => void }) {
  const stores = useApi<Store[]>("/stores");
  const brands = useApi<Brand[]>("/brands");
  const people = useApi<Salesperson[]>("/salespeople");
  const [query, setQuery] = useState("");
  const [brandFilter, setBrandFilter] = useState("all");
  const [name, setName] = useState("");
  const [location, setLocation] = useState("");
  const [brandId, setBrandId] = useState("");
  const [message, setMessage] = useState("");

  const brandName = useMemo(() => Object.fromEntries((brands.data ?? []).map((b) => [b.id, b.name])), [brands.data]);
  const staffCount = useMemo(() => {
    const c: Record<string, number> = {};
    for (const p of people.data ?? []) c[p.store_id] = (c[p.store_id] ?? 0) + 1;
    return c;
  }, [people.data]);

  const rows = (stores.data ?? []).filter(
    (s) => (brandFilter === "all" || s.brand_id === brandFilter) && s.name.toLowerCase().includes(query.trim().toLowerCase()),
  );

  async function create() {
    if (!name.trim() || !brandId) return setMessage("Choose a brand and enter a store name.");
    try {
      await api("POST", "/stores", { name: name.trim(), brand_id: brandId, location: location.trim() || null });
      setName("");
      setLocation("");
      setMessage("Store added.");
      stores.retry();
    } catch (e) {
      setMessage(errorText(e));
    }
  }

  return (
    <>
      <PageHead title="Stores" sub="Locations, the brand each belongs to, and who works there." actions={<button className="btn" onClick={onOpenOnboarding}>Guided onboarding</button>} />
      <Card>
        <CardHead
          title="All stores"
          sub={stores.data ? `${rows.length} shown` : "Loading stores"}
          actions={
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <label className="search" style={{ minWidth: 200 }}>
                <Search size={16} aria-hidden="true" />
                <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search stores" aria-label="Search stores" />
              </label>
              <select className="select" value={brandFilter} onChange={(e) => setBrandFilter(e.target.value)} aria-label="Filter by brand">
                <option value="all">All brands</option>
                {(brands.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
              <button className="btn sm" disabled={rows.length === 0} onClick={() => downloadCsv("stores.csv", rows.map((s) => ({ store: s.name, brand: brandName[s.brand_id] ?? "", location: s.location, salespeople: staffCount[s.id] ?? 0 })))}>
                <Download size={14} aria-hidden="true" /> Export CSV
              </button>
            </div>
          }
        />
        {stores.loading && <Skeleton />}
        {stores.error && <ErrorState message={stores.error} onRetry={stores.retry} />}
        {stores.data && rows.length === 0 && <EmptyState title="No stores to show" body="Add a store below, or change the filters." />}
        {rows.length > 0 && (
          <div className="table-wrap">
            <table className="data">
              <thead><tr><th>Store</th><th>Brand</th><th>Location</th><th className="num">Salespeople</th><th>Status</th></tr></thead>
              <tbody>
                {rows.map((s) => {
                  const people = staffCount[s.id] ?? 0;
                  return (
                    <tr key={s.id}>
                      <td><button className="row-link" onClick={() => onOpen(s.id)}>{s.name}</button></td>
                      <td>{brandName[s.brand_id] ?? "—"}</td>
                      <td className="muted">{s.location ?? "No location"}</td>
                      <td className="num">{people}</td>
                      <td>{people === 0 ? <StatusBadge tone="warn">No salespeople</StatusBadge> : <StatusBadge tone="neutral">Staffed</StatusBadge>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div style={{ marginTop: 16 }} className="grid split-2">
        <Card>
          <CardHead title="Add a store" sub="A store belongs to exactly one brand." />
          <div style={{ display: "grid", gap: 12 }}>
            <label className="small muted">Brand
              <select className="select" style={{ width: "100%", marginTop: 6 }} value={brandId} onChange={(e) => setBrandId(e.target.value)}>
                <option value="">Choose a brand</option>
                {(brands.data ?? []).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
              </select>
            </label>
            <label className="small muted">Store name
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="small muted">Location
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={location} onChange={(e) => setLocation(e.target.value)} />
            </label>
            <button className="btn primary" onClick={create}>Add store</button>
            {message && <p role="status" className="muted small">{message}</p>}
          </div>
        </Card>
      </div>
    </>
  );
}
