export interface GNode { id: string; label: string; sub?: string; color: string; layer: number; dashed?: boolean; badge?: string }
export interface GEdge { from: string; to: string; kind?: string }

/** Left-to-right layered graph: each node sits in column `layer`, rows in input order. */
export function Graph({ nodes, edges, selected, onSelect, testId = "graph", label }: {
  nodes: GNode[]; edges: GEdge[]; selected?: string; onSelect?: (id: string) => void; testId?: string; label: string;
}) {
  const W = 172, H = 46, GX = 56, GY = 14;
  const layers = Array.from(new Set(nodes.map((n) => n.layer))).sort((a, b) => a - b);
  const pos = new Map<string, { x: number; y: number }>();
  layers.forEach((l, li) => nodes.filter((n) => n.layer === l).forEach((n, ri) => pos.set(n.id, { x: 10 + li * (W + GX), y: 10 + ri * (H + GY) })));
  const width = 20 + layers.length * (W + GX) - GX;
  const height = 20 + Math.max(1, ...layers.map((l) => nodes.filter((n) => n.layer === l).length)) * (H + GY) - GY;
  return (
    <div className="dag-scroll" data-testid={testId}>
      <svg width={width} height={height} role="img" aria-label={label}>
        <defs>
          <marker id={`arrow-${testId}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8" />
          </marker>
        </defs>
        {edges.map((e) => {
          const a = pos.get(e.from), b = pos.get(e.to);
          if (!a || !b) return null;
          const x1 = a.x + W, y1 = a.y + H / 2, x2 = b.x - 2, y2 = b.y + H / 2, mx = (x1 + x2) / 2;
          return <path key={`${e.from}->${e.to}`} d={`M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`} fill="none"
            stroke={e.kind === "calls" ? "#c2410c" : "#94a3b8"} strokeDasharray={e.kind === "calls" ? "4 3" : undefined} strokeWidth={1.4} markerEnd={`url(#arrow-${testId})`} />;
        })}
        {nodes.map((n) => {
          const p = pos.get(n.id)!;
          return (
            <g key={n.id} transform={`translate(${p.x},${p.y})`} className="dag-node" onClick={() => onSelect?.(n.id)} data-testid={`${testId}-node`}
              data-node={n.id} style={{ cursor: onSelect ? "pointer" : "default" }} role={onSelect ? "button" : undefined} aria-label={n.label}>
              <rect width={W} height={H} rx={6} fill="#fff" stroke={selected === n.id ? "#0f172a" : n.color} strokeWidth={selected === n.id ? 3 : 1.4}
                strokeDasharray={n.dashed ? "4 3" : undefined} />
              <rect width={6} height={H} rx={3} fill={n.color} />
              <text x={12} y={17} fontSize={9.5} fill="#64748b">{n.sub}</text>
              <text x={12} y={33} fontSize={11} fill="#0f172a">{n.label.length > 23 ? n.label.slice(0, 22) + "…" : n.label}</text>
              {n.badge && <text x={W - 6} y={17} fontSize={9.5} textAnchor="end" fill={n.badge === "FAIL" ? "#b91c1c" : "#15803d"} fontWeight={700}>{n.badge}</text>}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
