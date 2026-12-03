import { useMemo, useState } from "react";

export type SortDir = "asc" | "desc";
export interface SortState<K extends string> { key: K; dir: SortDir }

/**
 * Filter and sort rows for a table. `accessors` maps each sortable column to a
 * value; `search` matches the text of every column in `searchKeys`.
 */
export function useTable<T, K extends string>(
  rows: T[],
  accessors: Record<K, (row: T) => string | number | null | undefined>,
  initial: SortState<K>,
) {
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortState<K>>(initial);

  const view = useMemo(() => {
    const q = query.trim().toLowerCase();
    const keys = Object.keys(accessors) as K[];
    const filtered = q
      ? rows.filter((r) => keys.some((k) => String(accessors[k](r) ?? "").toLowerCase().includes(q)))
      : rows;
    const get = accessors[sort.key];
    const sign = sort.dir === "asc" ? 1 : -1;
    return [...filtered].sort((a, b) => {
      const av = get(a) ?? "";
      const bv = get(b) ?? "";
      if (typeof av === "number" && typeof bv === "number") return (av - bv) * sign;
      return String(av).localeCompare(String(bv), undefined, { numeric: true }) * sign;
    });
  }, [rows, query, sort, accessors]);

  function toggle(key: K) {
    setSort((s) => (s.key === key ? { key, dir: s.dir === "asc" ? "desc" : "asc" } : { key, dir: "asc" }));
  }

  return { view, query, setQuery, sort, toggle, total: rows.length, shown: view.length };
}
