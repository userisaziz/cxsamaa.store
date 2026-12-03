import { Bell, Menu, Search, UserRound } from "lucide-react";
import type { ReactNode } from "react";

export type Range = "today" | "7d" | "30d" | "custom";
export const RANGE_LABEL: Record<Range, string> = { today: "Today", "7d": "Last 7 days", "30d": "Last 30 days", custom: "Custom range" };

export function Topbar({
  title, crumbs, range, onRange, onMenu, right,
}: {
  title: string;
  crumbs: string[];
  range?: Range;
  onRange?: (r: Range) => void;
  onMenu: () => void;
  right?: ReactNode;
}) {
  return (
    <header className="topbar">
      <button className="icon-btn menu-btn" onClick={onMenu} aria-label="Open navigation" aria-expanded="false">
        <Menu size={18} />
      </button>
      <nav className="crumbs" aria-label="Breadcrumb">
        {crumbs.map((c, i) => (
          <span key={c} style={{ display: "inline-flex", gap: 8, alignItems: "center" }}>
            {i > 0 && <span aria-hidden="true">/</span>}
            <span>{c}</span>
          </span>
        ))}
      </nav>
      <div className="spacer" />
      <label className="search">
        <Search size={16} aria-hidden="true" />
        <input placeholder={`Search ${title.toLowerCase()}`} aria-label="Search" />
      </label>
      {range && onRange && (
        <label>
          <span className="sr-only" style={{ position: "absolute", left: -9999 }}>Date range</span>
          <select className="select" value={range} onChange={(e) => onRange(e.target.value as Range)} aria-label="Date range">
            {(Object.keys(RANGE_LABEL) as Range[]).map((r) => (
              <option key={r} value={r}>{RANGE_LABEL[r]}</option>
            ))}
          </select>
        </label>
      )}
      <button className="icon-btn" aria-label="Notifications, none unread">
        <Bell size={18} />
      </button>
      <button className="icon-btn" aria-label="Profile menu">
        <UserRound size={18} />
      </button>
      {right}
    </header>
  );
}
