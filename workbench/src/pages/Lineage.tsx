import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Graph, type GNode } from "../components/Graph";
import { KIND_COLOR, KIND_LABEL, useData } from "../data";

export default function Lineage() {
  const { inventory: inv } = useData();
  const [params, setParams] = useSearchParams();
  const requested = params.get("focus");
  const focus = requested && inv.lineage.nodes.some((n) => n.id === requested) ? requested : "table:WARRANTY_CLAIMS";
  const depth = Number(params.get("depth") ?? 3);
  const nodes = new Map(inv.lineage.nodes.map((n) => [n.id, n]));
  const assets = new Map(inv.assets.map((a) => [a.key, a]));
  const { shown, edges } = useMemo(() => {
    const layer = new Map<string, number>([[focus, 0]]);
    const walk = (dir: 1 | -1) => {
      let frontier = [focus];
      for (let d = 1; d <= depth && frontier.length; d++) {
        const next: string[] = [];
        for (const id of frontier) {
          for (const e of inv.lineage.edges) {
            const other = dir === 1 ? (e.from === id ? e.to : null) : e.to === id ? e.from : null;
            if (other && !layer.has(other)) { layer.set(other, d * dir); next.push(other); }
          }
        }
        frontier = next;
      }
    };
    walk(1); walk(-1);
    const ids = new Set(layer.keys());
    return {
      shown: [...layer.entries()].map(([id, l]) => {
        const n = nodes.get(id);
        const a = assets.get(id);
        return { id, label: n?.label ?? id, sub: KIND_LABEL[n?.kind ?? ""] ?? n?.kind, color: KIND_COLOR[n?.kind ?? ""] ?? "#64748b", layer: l,
          dashed: a?.disposition === "RETIRE" } as GNode;
      }).sort((a, b) => a.label.localeCompare(b.label)),
      edges: inv.lineage.edges.filter((e) => ids.has(e.from) && ids.has(e.to) && (layer.get(e.to)! > layer.get(e.from)! || e.kind === "calls")),
    };
  }, [focus, depth, inv.lineage]); // eslint-disable-line react-hooks/exhaustive-deps
  const downstream = shown.filter((n) => n.layer > 0);
  const consumers = downstream.map((n) => nodes.get(n.id)).filter((n) => n?.kind === "consumer");
  const options = inv.lineage.nodes;
  return (
    <div className="page" data-testid="page-lineage">
      <header className="page-head">
        <div>
          <h1>Lineage &amp; impact</h1>
          <p className="muted">Upstream on the left, downstream on the right. Click any node to re-centre. Dashed = proposed for retirement.</p>
        </div>
        <div className="filters">
          <label>Focus{" "}
            <select value={focus} onChange={(e) => setParams({ focus: e.target.value, depth: String(depth) })} data-testid="lineage-focus">
              {options.map((n) => <option key={n.id} value={n.id}>{KIND_LABEL[n.kind] ?? n.kind} · {n.label}</option>)}
            </select>
          </label>
          <label>Depth{" "}
            <select value={depth} onChange={(e) => setParams({ focus, depth: e.target.value })} data-testid="lineage-depth">
              {[1, 2, 3, 4, 6].map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </label>
        </div>
      </header>
      <section className="panel">
        <Graph nodes={shown} edges={edges} selected={focus} onSelect={(id) => setParams({ focus: id, depth: String(depth) })} testId="lineage" label="Lineage graph" />
      </section>
      <div className="two-col">
        <section className="panel" data-testid="impact">
          <h3>Impact if <span className="mono">{nodes.get(focus)?.label ?? focus}</span> changes</h3>
          <p className="small muted">{downstream.length} downstream objects within {depth} hops.</p>
          {consumers.length ? (
            <table className="plain small"><tbody>
              {consumers.map((c) => <tr key={c!.id} data-testid="impact-consumer"><td><b>{c!.label}</b></td><td className="muted">{c!.type}</td><td>{c!.owner}</td><td className="num">{c!.access90d} reads/90d</td><td className="muted">last {c!.lastAccess}</td></tr>)}
            </tbody></table>
          ) : <p className="muted small">No downstream consumers in range.</p>}
        </section>
        <section className="panel">
          <h3>Selected</h3>
          {assets.get(focus) ? (
            <p><Link to={`/inventory?open=${encodeURIComponent(focus)}`} data-testid="lineage-open">Open {assets.get(focus)!.name} in the inventory →</Link></p>
          ) : <p className="muted small">{KIND_LABEL[nodes.get(focus)?.kind ?? ""] ?? "External object"}</p>}
          <div className="legend small">
            {["file", "mapping", "workflow", "package", "trigger", "table", "mview", "consumer"].map((k) => (
              <span key={k}><i style={{ background: KIND_COLOR[k] }} /> {KIND_LABEL[k]}</span>
            ))}
          </div>
        </section>
      </div>
    </div>
  );
}
