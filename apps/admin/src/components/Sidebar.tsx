import { BarChart3, Building2, GraduationCap, Headphones, LayoutDashboard, Mic, Rocket, Settings, ShieldCheck, Smartphone, Sparkles, Store, Users, Waves } from "lucide-react";
import type { ReactNode } from "react";

export type Page =
  | "overview" | "analytics" | "insights"
  | "brands" | "stores" | "salespeople" | "onboarding"
  | "interactions" | "recordings" | "coaching"
  | "devices" | "team" | "settings";

interface NavItem { id: Page; label: string; icon: ReactNode }
export const NAV: { group: string; items: NavItem[] }[] = [
  { group: "Workspace", items: [
    { id: "overview", label: "Overview", icon: <LayoutDashboard size={18} /> },
    { id: "analytics", label: "Analytics", icon: <BarChart3 size={18} /> },
    { id: "insights", label: "AI Insights", icon: <Sparkles size={18} /> },
  ] },
  { group: "Organization", items: [
    { id: "brands", label: "Brands", icon: <Building2 size={18} /> },
    { id: "stores", label: "Stores", icon: <Store size={18} /> },
    { id: "salespeople", label: "Salespeople", icon: <Users size={18} /> },
    { id: "onboarding", label: "Onboarding", icon: <Rocket size={18} /> },
  ] },
  { group: "Intelligence", items: [
    { id: "interactions", label: "Interactions", icon: <Headphones size={18} /> },
    { id: "recordings", label: "Recordings", icon: <Mic size={18} /> },
    { id: "coaching", label: "Coaching", icon: <GraduationCap size={18} /> },
  ] },
  { group: "System", items: [
    { id: "devices", label: "Devices & Hubs", icon: <Smartphone size={18} /> },
    { id: "team", label: "Team & Access", icon: <ShieldCheck size={18} /> },
    { id: "settings", label: "Settings", icon: <Settings size={18} /> },
  ] },
];

export function Sidebar({ page, onNavigate, open, onClose }: { page: Page; onNavigate: (p: Page) => void; open: boolean; onClose: () => void }) {
  return (
    <aside className={`sidebar ${open ? "open" : ""}`} aria-label="Primary">
      <div className="brand-mark">
        <div className="brand-logo" aria-hidden="true">S</div>
        <div>
          <div className="brand-name">SAMAA</div>
          <div className="brand-sub">Retail intelligence</div>
        </div>
      </div>
      {NAV.map((g) => (
        <nav className="nav-group" key={g.group} aria-label={g.group}>
          <div className="nav-label">{g.group}</div>
          {g.items.map((item) => (
            <button
              key={item.id}
              className="nav-item"
              aria-current={page === item.id ? "page" : undefined}
              title={item.label}
              onClick={() => {
                onNavigate(item.id);
                onClose();
              }}
            >
              {item.icon}
              <span className="nav-text">{item.label}</span>
            </button>
          ))}
        </nav>
      ))}
      <div className="sidebar-foot">
        <div className="avatar" aria-hidden="true"><Waves size={16} /></div>
        <div className="who">
          <div style={{ color: "#fff", fontWeight: 500, fontSize: 13 }}>Admin workspace</div>
          <div style={{ fontSize: 12, color: "#8ea597" }}>Full access</div>
        </div>
      </div>
    </aside>
  );
}

