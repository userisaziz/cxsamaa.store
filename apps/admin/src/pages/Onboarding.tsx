import { Check, Copy } from "lucide-react";
import { useState } from "react";
import { api, errorText } from "../api/client";
import { Card, CardHead, PageHead } from "../components/ui";
import type { Brand, Salesperson, Store, UserRole } from "../lib/types";
import { ROLE_LABEL } from "../lib/types";

const STEPS = ["Brand", "Stores", "Team", "Salespeople", "Done"] as const;
type Step = (typeof STEPS)[number];

export default function Onboarding() {
  const [step, setStep] = useState<Step>("Brand");
  const [brand, setBrand] = useState<Brand | null>(null);
  const [stores, setStores] = useState<Store[]>([]);
  const [people, setPeople] = useState<Salesperson[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  // brand form
  const [brandName, setBrandName] = useState("");
  const [brandDesc, setBrandDesc] = useState("");
  // store form
  const [storeName, setStoreName] = useState("");
  const [storeLoc, setStoreLoc] = useState("");
  // team form
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<UserRole>("STORE_MANAGER");
  const [storeFor, setStoreFor] = useState("");
  const [invited, setInvited] = useState<{ email: string; password: string }[]>([]);
  // salesperson form
  const [spName, setSpName] = useState("");
  const [spStore, setSpStore] = useState("");
  const [spEmail, setSpEmail] = useState("");

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await fn();
    } catch (e) {
      setMessage(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  const index = STEPS.indexOf(step);

  return (
    <>
      <PageHead title="Onboard a brand" sub="Set up the brand, its stores, the people who manage them, and the salespeople who record." />
      <ol aria-label="Onboarding progress" style={{ display: "flex", gap: 8, listStyle: "none", padding: 0, margin: "0 0 20px", flexWrap: "wrap" }}>
        {STEPS.map((s, i) => (
          <li key={s} aria-current={s === step ? "step" : undefined}
              className="badge" style={{ background: i <= index ? "var(--mint-soft)" : "#eef2ef", color: i <= index ? "var(--accent)" : "var(--ink-2)" }}>
            {i < index ? <Check size={12} aria-hidden="true" /> : `${i + 1}.`} {s}
          </li>
        ))}
      </ol>

      {step === "Brand" && (
        <Card>
          <CardHead title="1. The brand" sub="The top of the hierarchy: Brand, then Store, then Salesperson, then Interaction." />
          <div style={{ display: "grid", gap: 12, maxWidth: 520 }}>
            <label className="small muted">Brand name
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={brandName} onChange={(e) => setBrandName(e.target.value)} />
            </label>
            <label className="small muted">Description (optional)
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={brandDesc} onChange={(e) => setBrandDesc(e.target.value)} />
            </label>
            <div>
              <button className="btn primary" disabled={busy || brandName.trim().length < 2}
                onClick={() => run(async () => {
                  const created = await api<Brand>("POST", "/brands", { name: brandName.trim(), description: brandDesc.trim() || null });
                  setBrand(created);
                  setStep("Stores");
                })}>
                Create brand and continue
              </button>
            </div>
          </div>
        </Card>
      )}

      {step === "Stores" && brand && (
        <Card>
          <CardHead title="2. Stores" sub={`Add the locations for ${brand.name}. Each store belongs to this brand.`} />
          <div style={{ display: "grid", gap: 12, maxWidth: 520 }}>
            <label className="small muted">Store name
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={storeName} onChange={(e) => setStoreName(e.target.value)} />
            </label>
            <label className="small muted">Location
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={storeLoc} onChange={(e) => setStoreLoc(e.target.value)} />
            </label>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button className="btn" disabled={busy || !storeName.trim()}
                onClick={() => run(async () => {
                  const s = await api<Store>("POST", "/stores", { name: storeName.trim(), brand_id: brand.id, location: storeLoc.trim() || null });
                  setStores((prev) => [...prev, s]);
                  setStoreName(""); setStoreLoc("");
                })}>Add store</button>
              <button className="btn primary" disabled={stores.length === 0} onClick={() => setStep("Team")}>Continue to team</button>
            </div>
            <ul className="small" style={{ paddingLeft: 18, margin: 0 }}>
              {stores.map((s) => <li key={s.id}>{s.name}{s.location ? `, ${s.location}` : ""}</li>)}
            </ul>
          </div>
        </Card>
      )}

      {step === "Team" && brand && (
        <Card>
          <CardHead title="3. Team" sub="Invite the managers and operations staff. A temporary password is shown once. Share it securely; no email is sent yet." />
          <div style={{ display: "grid", gap: 12, maxWidth: 560 }}>
            <label className="small muted">Full name
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </label>
            <label className="small muted">Email
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={email} onChange={(e) => setEmail(e.target.value)} type="email" />
            </label>
            <label className="small muted">Role
              <select className="select" style={{ width: "100%", marginTop: 6 }} value={role} onChange={(e) => setRole(e.target.value as UserRole)}>
                <option value="STORE_MANAGER">{ROLE_LABEL.STORE_MANAGER}: manages one store</option>
                <option value="OPERATOR">{ROLE_LABEL.OPERATOR}: operational workflows across the brand</option>
              </select>
            </label>
            {role === "STORE_MANAGER" && (
              <label className="small muted">Store
                <select className="select" style={{ width: "100%", marginTop: 6 }} value={storeFor} onChange={(e) => setStoreFor(e.target.value)}>
                  <option value="">Choose a store</option>
                  {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </label>
            )}
            <div>
              <button className="btn primary" disabled={busy || !email.includes("@") || !fullName.trim() || (role === "STORE_MANAGER" && !storeFor)}
                onClick={() => run(async () => {
                  const out = await api<{ user: { email: string }; temporary_password: string }>("POST", "/admin/users", {
                    email: email.trim(), full_name: fullName.trim(), role, brand_id: brand.id,
                    store_id: role === "STORE_MANAGER" ? storeFor : null, salesperson_id: null,
                  });
                  setInvited((prev) => [...prev, { email: out.user.email, password: out.temporary_password }]);
                  setEmail(""); setFullName("");
                })}>
                Invite team member
              </button>
            </div>
            {invited.length > 0 && (
              <div className="notice" role="status">
                <strong>Share these once. They will not be shown again.</strong>
                <ul style={{ margin: "8px 0 0", paddingLeft: 18 }}>
                  {invited.map((i) => (
                    <li key={i.email}>{i.email}: <code className="tabular">{i.password}</code>
                      <button className="btn sm" style={{ marginLeft: 8 }} onClick={() => navigator.clipboard?.writeText(i.password)} aria-label={`Copy password for ${i.email}`}><Copy size={12} /></button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <div>
              <button className="btn primary" onClick={() => setStep("Salespeople")}>Continue to salespeople</button>
            </div>
          </div>
        </Card>
      )}

      {step === "Salespeople" && brand && (
        <Card>
          <CardHead title="4. Salespeople" sub="Add the people who record conversations. Voice enrollment happens later, in the mobile app, with their consent." />
          <div style={{ display: "grid", gap: 12, maxWidth: 520 }}>
            <label className="small muted">Store
              <select className="select" style={{ width: "100%", marginTop: 6 }} value={spStore} onChange={(e) => setSpStore(e.target.value)}>
                <option value="">Choose a store</option>
                {stores.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
            <label className="small muted">Name
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={spName} onChange={(e) => setSpName(e.target.value)} />
            </label>
            <label className="small muted">Email (optional)
              <input className="input" style={{ width: "100%", marginTop: 6 }} value={spEmail} onChange={(e) => setSpEmail(e.target.value)} />
            </label>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button className="btn" disabled={busy || !spName.trim() || !spStore}
                onClick={() => run(async () => {
                  const p = await api<Salesperson>("POST", "/salespeople", { name: spName.trim(), store_id: spStore, email: spEmail.trim() || null });
                  setPeople((prev) => [...prev, p]);
                  setSpName(""); setSpEmail("");
                })}>Add salesperson</button>
              <button className="btn primary" onClick={() => setStep("Done")}>Finish setup</button>
            </div>
            <ul className="small" style={{ paddingLeft: 18, margin: 0 }}>
              {people.map((p) => <li key={p.id}>{p.name}</li>)}
            </ul>
          </div>
        </Card>
      )}

      {step === "Done" && brand && (
        <Card>
          <CardHead title="Setup complete" sub={`${brand.name} is ready.`} />
          <ul className="small">
            <li>{stores.length} store{stores.length === 1 ? "" : "s"}</li>
            <li>{invited.length} team member{invited.length === 1 ? "" : "s"} invited</li>
            <li>{people.length} salesperson{people.length === 1 ? "" : "s"} added</li>
          </ul>
          <p className="muted small" style={{ marginTop: 12 }}>Next: upload the first recordings from Recordings, and set the processing schedule in Settings.</p>
        </Card>
      )}

      {message && <p role="alert" className="muted small" style={{ marginTop: 12 }}>{message}</p>}
    </>
  );
}
