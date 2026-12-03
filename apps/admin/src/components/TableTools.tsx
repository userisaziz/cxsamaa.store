import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import type { SortDir, SortState } from "../lib/table";

/** Search box above a table. */
export function TableSearch({ value, onChange, label, shown, total }: { value: string; onChange: (v: string) => void; label: string; shown: number; total: number }) {
  return (
    <div className="row-between" style={{ marginBottom: 12 }}>
      <input className="input" type="search" aria-label={label} placeholder={label} value={value} onChange={(e) => onChange(e.target.value)} style={{ maxWidth: 320 }} />
      <span className="muted small" role="status">
        {value ? `${shown} of ${total}` : `${total} ${total === 1 ? "row" : "rows"}`}
      </span>
    </div>
  );
}

/** A column header that sorts when clicked. aria-sort tells assistive tech the direction. */
export function SortTh<K extends string>({
  col, label, sort, onSort, num,
}: { col: K; label: string; sort: SortState<K>; onSort: (k: K) => void; num?: boolean }) {
  const active = sort.key === col;
  const dir: SortDir | null = active ? sort.dir : null;
  return (
    <th scope="col" className={num ? "num" : undefined} aria-sort={dir ? (dir === "asc" ? "ascending" : "descending") : "none"}>
      <button type="button" className="sort-btn" onClick={() => onSort(col)}>
        {label}
        <span aria-hidden="true" className="sort-mark">
          {dir === "asc" ? <ArrowUp size={12} /> : dir === "desc" ? <ArrowDown size={12} /> : <ArrowUpDown size={12} />}
        </span>
      </button>
    </th>
  );
}

/** Shown when a search matches nothing. */
export function NoMatches({ onClear }: { onClear: () => void }) {
  return (
    <div className="state">
      <p className="muted">No rows match this search.</p>
      <button className="btn sm" onClick={onClear}>Clear search</button>
    </div>
  );
}
