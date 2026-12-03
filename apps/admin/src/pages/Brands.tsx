import { Download, Plus, Search } from "lucide-react";
import { downloadCsv } from "../lib/csv";
import { useMemo, useState } from "react";
import { api, errorText } from "../api/client";
import { Card, CardHead, EmptyState, ErrorState, PageHead, Skeleton } from "../components/ui";
import { useApi } from "../lib/useApi";
import type { Brand, Store } from "../lib/types";

export default function Brands({ onOpenOnboarding, onOpen }: { onOpenOnboarding: () => void; onOpen: (id: string) => void }) {
  const brands = useApi<Brand[]>("/brands");
  const stores = useApi<Store[]>("/stores");
  const [query, setQuery] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [message, setMessage] = useState("");
  const [saving, setSaving] = useState(false);

  const storeCount = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const s of stores.data ?? []) counts[s.brand_id] = (counts[s.brand_id] ?? 0) + 1;
    return counts;
  }, [stores.data]);

  const rows = (brands.data ?? []).filter((b) => b.name.toLowerCase().includes(query.trim().toLowerCase()));

  async function create() {
    if (name.trim().length < 2) return setMessage("Enter a brand name of at least two characters.");
    setSaving(true);
    try {
      await api("POST", "/brands", { name: name.trim(), description: description.trim() || null });
      setName("");
      setDescription("");
      setMessage("Brand created.");
      brands.retry();
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <PageHead
        title="Brands"
        sub="Every brand, its stores and its size. Create a brand here or walk through onboarding."
        actions={<button className="btn" onClick={onOpenOnboarding}>Guided onboarding</button>}
      />
      <div className="grid split-2">
        <Card>
          <CardHead
            title="All brands"
            sub={brands.data ? `${brands.data.length} brand${brands.data.length === 1 ? "" : "s"}` : "Loading brands"}
            actions={
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                <label className="search" style={{ minWidth: 200 }}>
                  <Search size={16} aria-hidden="true" />
                  <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search brands" aria-label="Search brands" />
                </label>
                <button className="btn sm" disabled={rows.length === 0} onClick={() => downloadCsv("brands.csv", rows.map((b) => ({ name: b.name, description: b.description, stores: storeCount[b.id] ?? 0 })))}>
                  <Download size={14} aria-hidden="true" /> Export CSV
                </button>
              </div>
            }
          />
          {brands.loading && <Skeleton />}
          {brands.error && <ErrorState message={brands.error} onRetry={brands.retry} />}
          {brands.data && rows.length === 0 && (
            <EmptyState title={query ? "No brands match" : "No brands yet"} body={query ? "Try a different name." : "Create the first brand to start onboarding stores."} />
          )}
          {rows.length > 0 && (
            <div className="table-wrap">
              <table className="data">
                <thead><tr><th>Brand</th><th>Description</th><th className="num">Stores</th></tr></thead>
                <tbody>
                  {rows.map((b) => (
                    <tr key={b.id}>
                      <td><button className="row-link" onClick={() => onOpen(b.id)}>{b.name}</button></td>
                      <td className="muted">{b.description ?? "No description"}</td>
                      <td className="num">{storeCount[b.id] ?? 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card>
          <CardHead title="Add a brand" sub="Stores and team members are added next." />
          <div style={{ display: "grid", gap: 12 }}>
            <label className="small muted">Brand name
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            <label className="small muted">Description (optional)
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={description} onChange={(e) => setDescription(e.target.value)} />
            </label>
            <button className="btn primary" onClick={create} disabled={saving}>
              <Plus size={16} aria-hidden="true" /> {saving ? "Creating" : "Create brand"}
            </button>
            {message && <p role="status" className="muted small">{message}</p>}
          </div>
        </Card>
      </div>
    </>
  );
}
