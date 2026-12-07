import { useEffect, useRef, useState } from "react";
import { StatusBadge } from "../components/Badges";
import { Drawer } from "../components/Drawer";
import { fmtNum, useData, useReload, type OutputRecon, type Status } from "../data";

interface RunState { status: "idle" | "running" | "finished"; command?: string; startedAt: string | null; finishedAt: string | null; exitCode: number | null; log: string }

function useRun() {
  const reload = useReload();
  const [run, setRun] = useState<RunState | null>(null);
  const timer = useRef<number | null>(null);
  const poll = () => {
    fetch("/api/run", { cache: "no-store" }).then((r) => (r.ok ? r.json() : null)).then((s: RunState | null) => {
      setRun(s);
      if (s?.status === "running") timer.current = window.setTimeout(poll, 1500);
      else if (s?.status === "finished" && timer.current !== null) { timer.current = null; reload(); }
    }).catch(() => setRun(null));
  };
  useEffect(() => { poll(); return () => { if (timer.current) window.clearTimeout(timer.current); }; }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const start = async (command: "all" | "reconcile") => {
    const res = await fetch("/api/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ command }) });
    if (res.ok || res.status === 409) { timer.current = 0; poll(); }
  };
  return { run, start };
}

export default function Reconciliation() {
  const data = useData();
  const rec = data.reconciliation;
  const { run, start } = useRun();
  const [filter, setFilter] = useState<Status | "ALL">("ALL");
  const [open, setOpen] = useState<OutputRecon | null>(null);
  const running = run?.status === "running";
  const outputs = (rec?.outputs ?? []).filter((o) => filter === "ALL" || o.status === filter);
  return (
    <div className="page" data-testid="page-reconciliation">
      <header className="page-head">
        <div>
          <h1>Reconciliation</h1>
          <p className="muted">Every table the Oracle close wrote on {data.inventory.runDate}, compared row-for-row by key with the Databricks gold table built from the same snapshot and landing files.</p>
        </div>
        <div className="run-box">
          <div className="row-between">
            <button className="btn primary" disabled={running} onClick={() => start("all")} data-testid="run-all">{running ? "Running…" : "Run pipeline + reconcile"}</button>
            <button className="btn" disabled={running} onClick={() => start("reconcile")} data-testid="run-reconcile">Reconcile only</button>
          </div>
          {run && run.status !== "idle" && (
            <span className="small muted" data-testid="run-status">{run.status === "running" ? `Running ${run.command}… started ${run.startedAt}` : `Last run ${run.command}: exit ${run.exitCode} at ${run.finishedAt}`}</span>
          )}
        </div>
      </header>
      {run?.log && <details className="panel" data-testid="run-log"><summary>Run log</summary><pre className="code">{run.log}</pre></details>}
      <section className="grid-4">
        {(["PASS", "FAIL", "PENDING"] as Status[]).map((s) => (
          <button key={s} className={`stat clickable-stat${filter === s ? " active" : ""}`} onClick={() => setFilter(filter === s ? "ALL" : s)} data-testid={`summary-${s.toLowerCase()}`}>
            <div className="stat-num">{rec?.summary[s] ?? (s === "PENDING" ? 7 : 0)}</div><div className="muted">{s.toLowerCase()}</div>
          </button>
        ))}
        <div className="stat"><div className="stat-num">{rec ? fmtNum(rec.outputs.reduce((a, o) => a + (o.oracleRows ?? 0), 0)) : "—"}</div><div className="muted">Oracle rows compared</div></div>
      </section>
      {!rec ? <div className="panel empty" data-testid="recon-empty">No reconciliation yet. Run the pipeline to build the gold tables and compare them with the Oracle golden outputs.</div> : (
        <div className="table-wrap" data-testid="recon-table">
          <table>
            <thead><tr><th>Oracle output</th><th>Gold table</th><th>Keys</th><th>Status</th><th className="num">Oracle rows</th><th className="num">Databricks rows</th><th className="num">Mismatched</th><th className="num">Missing</th><th className="num">Extra</th></tr></thead>
            <tbody>
              {outputs.map((o) => (
                <tr key={o.name} className="clickable" onClick={() => setOpen(o)} data-testid="recon-row">
                  <td className="mono">{o.oracle}</td><td className="mono">{o.target}</td><td className="small mono">{o.keys.join(", ")}</td><td><StatusBadge value={o.status} /></td>
                  <td className="num">{fmtNum(o.oracleRows)}</td><td className="num">{fmtNum(o.targetRows)}</td><td className="num">{fmtNum(o.mismatchedRows)}</td>
                  <td className="num">{fmtNum(o.missingInDatabricks)}</td><td className="num">{fmtNum(o.extraInDatabricks)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {!outputs.length && <div className="empty">No outputs with status {filter}.</div>}
          <div className="table-foot muted">Generated {rec.generatedAt}</div>
        </div>
      )}
      {open && (
        <Drawer title={open.oracle} subtitle={`→ ${open.target}`} onClose={() => setOpen(null)}>
          <div className="row-between"><StatusBadge value={open.status} /><span className="small">{open.message}</span></div>
          <dl className="kv">
            <dt>Oracle rows</dt><dd>{fmtNum(open.oracleRows)}</dd><dt>Databricks rows</dt><dd>{fmtNum(open.targetRows)}</dd>
            <dt>Matched</dt><dd>{fmtNum(open.matchedRows)}</dd><dt>Mismatched</dt><dd>{fmtNum(open.mismatchedRows)}</dd>
            <dt>Missing in Databricks</dt><dd>{fmtNum(open.missingInDatabricks)}</dd><dt>Extra in Databricks</dt><dd>{fmtNum(open.extraInDatabricks)}</dd>
            <dt>Keys</dt><dd className="mono small">{open.keys.join(", ")}</dd><dt>Missing columns</dt><dd className="mono small">{open.missingColumns?.join(", ") || "—"}</dd>
          </dl>
          {open.columnMismatches && Object.keys(open.columnMismatches).length > 0 && (
            <><h4>Columns that differ</h4><div className="chips">{Object.entries(open.columnMismatches).map(([c, n]) => <span key={c} className="chip sev-high">{c}: {n}</span>)}</div></>
          )}
          {open.samples && open.samples.length > 0 && (
            <><h4>Sample differences</h4>
              <div className="mini-table"><table data-testid="recon-samples"><thead><tr><th>Key</th><th>Column</th><th>Oracle</th><th>Databricks</th></tr></thead>
                <tbody>{open.samples.map((s, i) => (
                  <tr key={i}><td className="mono small">{Object.values(s.key).join(" · ")}</td><td className="mono">{s.column}</td><td className="mono">{String(s.oracle)}</td><td className="mono">{String(s.databricks)}</td></tr>
                ))}</tbody></table></div></>
          )}
        </Drawer>
      )}
    </div>
  );
}
