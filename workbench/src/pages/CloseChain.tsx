import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { RunBadge } from "../components/Badges";
import { Graph, type GNode } from "../components/Graph";
import { useData, type RunEvent } from "../data";

const STEP_COLOR: Record<string, string> = { workflow: "#1d4ed8", command: "#64748b", session: "#2563eb", job: "#7c3aed", step: "#c2410c" };

function Calendar({ events, testId }: { events: RunEvent[]; testId: string }) {
  const byDay = new Map<string, RunEvent[]>();
  for (const e of events) byDay.set(e.at.slice(0, 10), [...(byDay.get(e.at.slice(0, 10)) ?? []), e]);
  const days = [...byDay.keys()].sort().slice(-90);
  return (
    <div className="cal" data-testid={testId}>
      {days.map((d) => {
        const ev = byDay.get(d)!;
        const failed = ev.some((e) => e.status === "FAILED");
        const late = ev.some((e) => e.info !== "" && !/rows routed to CLAIM_REJECTS$/.test(e.info));
        return <span key={d} className={`cal-day ${failed ? "fail" : late ? "warn" : "ok"}`} title={`${d}\n${ev.map((e) => `${e.task ?? ""} ${e.status} ${e.info}`.trim()).join("\n")}`} data-testid="cal-day" />;
      })}
    </div>
  );
}

export default function CloseChain() {
  const { inventory: inv } = useData();
  const steps = inv.closeChain;
  const [sel, setSel] = useState(steps.find((s) => s.kind === "job")?.id ?? steps[0]?.id);
  const nodes = useMemo<GNode[]>(() => {
    const depth = new Map<string, number>();
    const d = (id: string): number => {
      if (depth.has(id)) return depth.get(id)!;
      const s = steps.find((x) => x.id === id);
      const v = s && s.dependsOn.length ? Math.max(...s.dependsOn.map(d)) + 1 : 0;
      depth.set(id, v);
      return v;
    };
    return steps.map((s) => ({ id: s.id, label: s.label, sub: s.kind, color: STEP_COLOR[s.kind] ?? "#64748b", layer: d(s.id) }));
  }, [steps]);
  const edges = steps.flatMap((s) => s.dependsOn.map((f) => ({ from: f, to: s.id })));
  const step = steps.find((s) => s.id === sel);
  const asset = inv.assets.find((a) => a.key === step?.asset);
  const job = inv.assets.find((a) => a.key === "job:KCV_DAILY_CLOSE")?.runs;
  const wf = inv.assets.find((a) => a.key === "workflow:wf_KCV_DAILY_LOAD")?.runs;
  const incidents = [...(job?.history ?? []), ...(wf?.history ?? [])]
    .filter((e) => e.status === "FAILED" || (e.info !== "" && !/rows routed to CLAIM_REJECTS$/.test(e.info))).sort((a, b) => b.at.localeCompare(a.at)).slice(0, 12);
  return (
    <div className="page" data-testid="page-close">
      <header className="page-head">
        <div>
          <h1>Nightly close chain</h1>
          <p className="muted">05:30 PowerCenter load, then the 06:30 <span className="mono">KCV_DAILY_CLOSE</span> job. The two are only coupled by the clock.</p>
        </div>
      </header>
      <section className="panel">
        <Graph nodes={nodes} edges={edges} selected={sel} onSelect={setSel} testId="chain" label="Nightly close chain" />
        {step && (
          <div data-testid="chain-detail">
            <h4>{step.label} <span className="muted small">{step.kind}</span></h4>
            {step.detail && <pre className="code">{step.detail}</pre>}
            {asset && <Link to={`/inventory?open=${encodeURIComponent(asset.key)}`}>Open {asset.name} →</Link>}
          </div>
        )}
      </section>
      <div className="two-col">
        <section className="panel">
          <h3>KCV_DAILY_CLOSE</h3>
          {job && <p className="small">{job.runs90d} runs · {job.failed90d} failed · last <RunBadge value={job.lastStatus} /></p>}
          <Calendar events={job?.history ?? []} testId="cal-close" />
          <h3 style={{ marginTop: 14 }}>wf_KCV_DAILY_LOAD</h3>
          {wf && <p className="small">{wf.runs90d} session runs · {wf.failed90d} failed</p>}
          <Calendar events={wf?.history ?? []} testId="cal-wf" />
          <div className="legend small"><span><i className="ok" /> succeeded</span><span><i className="warn" /> late / retried</span><span><i className="fail" /> failed</span></div>
        </section>
        <section className="panel" data-testid="incidents">
          <h3>Incidents worth knowing before cut-over</h3>
          <ul className="queue">
            {incidents.map((e, i) => (
              <li key={i} data-testid="incident"><RunBadge value={e.status} /> <span className="mono small">{e.at}</span> {e.task && <span className="small muted">{e.task}</span>}
                <div className="small mono">{e.info}</div></li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
