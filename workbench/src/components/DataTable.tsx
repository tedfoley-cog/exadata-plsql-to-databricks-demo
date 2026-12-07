import { useMemo, useState, type ReactNode } from "react";

export interface Column<T> {
  key: string;
  label: string;
  render?: (row: T) => ReactNode;
  sortValue?: (row: T) => string | number;
  align?: "right";
}

export function DataTable<T>({ rows, columns, rowKey, onRowClick, search, testId, empty = "No rows match." }: {
  rows: T[]; columns: Column<T>[]; rowKey: (r: T) => string | number; onRowClick?: (r: T) => void;
  search?: (r: T) => string; testId: string; empty?: string;
}) {
  const [sort, setSort] = useState<{ key: string; dir: 1 | -1 } | null>(null);
  const [q, setQ] = useState("");
  const shown = useMemo(() => {
    let out = rows;
    if (q.trim() && search) {
      const needle = q.trim().toLowerCase();
      out = out.filter((r) => search(r).toLowerCase().includes(needle));
    }
    if (sort) {
      const col = columns.find((c) => c.key === sort.key);
      const val = (r: T) => (col?.sortValue ? col.sortValue(r) : String((r as Record<string, unknown>)[sort.key] ?? ""));
      out = [...out].sort((a, b) => {
        const va = val(a), vb = val(b);
        return (typeof va === "number" && typeof vb === "number" ? va - vb : String(va).localeCompare(String(vb))) * sort.dir;
      });
    }
    return out;
  }, [rows, q, sort, columns, search]);

  return (
    <div className="table-wrap" data-testid={testId}>
      {search && (
        <input className="search" type="search" placeholder="Search…" value={q} onChange={(e) => setQ(e.target.value)} data-testid={`${testId}-search`} aria-label="Search" />
      )}
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c.key} className={c.align === "right" ? "num" : ""}>
                <button className="th-btn" data-testid={`sort-${c.key}`} onClick={() => setSort((s) => (s?.key === c.key ? { key: c.key, dir: s.dir === 1 ? -1 : 1 } : { key: c.key, dir: 1 }))}>
                  {c.label}
                  <span className="sort-ind">{sort?.key === c.key ? (sort.dir === 1 ? "▲" : "▼") : ""}</span>
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((r) => (
            <tr key={rowKey(r)} className={onRowClick ? "clickable" : ""} onClick={() => onRowClick?.(r)} data-testid={`${testId}-row`}>
              {columns.map((c) => (
                <td key={c.key} className={c.align === "right" ? "num" : ""}>{c.render ? c.render(r) : String((r as Record<string, unknown>)[c.key] ?? "")}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {!shown.length && <div className="empty">{empty}</div>}
      <div className="table-foot muted" data-testid={`${testId}-count`}>{shown.length} of {rows.length}</div>
    </div>
  );
}
