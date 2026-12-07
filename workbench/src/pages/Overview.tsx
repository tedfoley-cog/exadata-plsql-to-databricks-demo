import { Link } from "react-router-dom";
import { DispositionBadge, FlagChips } from "../components/Badges";
import { KIND_LABEL, useData, type Disposition } from "../data";
import { useStore } from "../store";

const COUNT_LABEL: Record<string, string> = {
  packages: "PL/SQL packages", subprograms: "procedures & functions", plsqlLines: "lines of PL/SQL & SQL", triggers: "triggers",
  views: "views & MVs", schedulerJobs: "scheduler jobs", tables: "tables", mappings: "PowerCenter mappings", workflows: "PowerCenter workflows",
};

export default function Overview() {
  const { inventory: inv, reconciliation: rec, pipeline } = useData();
  const { decisions } = useStore();
  const reviewed = inv.reviewQueue.filter((r) => decisions.some((d) => d.assetKey === r.key)).length;
  const out = rec?.summary ?? { PASS: 0, FAIL: 0, PENDING: 0 };
  const totalOut = out.PASS + out.FAIL + out.PENDING;
  const total = Object.values(inv.dispositionSummary).reduce((a, b) => a + b, 0);
  const close = inv.assets.find((a) => a.key === "job:KCV_DAILY_CLOSE")?.runs;
  const gold = pipeline.flows.filter((f) => f.table.startsWith("gold_")).length;
  const steps = [
    { label: "Assess", done: true, detail: `${total} assets parsed from DDL, PL/SQL, PowerCenter XML and run history`, to: "/inventory" },
    { label: "Rationalize", done: reviewed === inv.reviewQueue.length, detail: `${reviewed} of ${inv.reviewQueue.length} human-review items decided`, to: "/decisions" },
    { label: "Convert", done: pipeline.ok === true && gold > 0, detail: `${gold} gold tables built · ${pipeline.flows.length} pipeline flows`, to: "/conversion" },
    { label: "Reconcile", done: totalOut > 0 && out.PASS === totalOut, detail: `${out.PASS}/${totalOut || 7} Oracle outputs at row-level parity`, to: "/reconciliation" },
  ];
  return (
    <div className="page" data-testid="page-overview">
      <header className="page-head">
        <div>
          <h1>KCV Vehicles — Exadata nightly close migration</h1>
          <p className="muted">{inv.system} · cut-over snapshot {inv.snapshotAsOf} · first Databricks close {inv.runDate} · all data synthetic</p>
        </div>
      </header>

      <section className="steps" data-testid="steps">
        {steps.map((s, i) => (
          <Link key={s.label} to={s.to} className={`step ${s.done ? "done" : ""}`} data-testid={`step-${s.label.toLowerCase()}`}>
            <div className="step-num">{s.done ? "✓" : i + 1}</div>
            <div>
              <div className="step-label">{s.label}</div>
              <div className="muted small">{s.detail}</div>
            </div>
          </Link>
        ))}
      </section>

      <section className="grid-4">
        {Object.entries(inv.counts).map(([k, v]) => (
          <div className="stat" key={k} data-testid={`count-${k}`}>
            <div className="stat-num">{v.toLocaleString("en-US")}</div>
            <div className="muted">{COUNT_LABEL[k] ?? k}</div>
          </div>
        ))}
      </section>

      <div className="two-col">
        <div className="page">
          <section className="panel">
            <h3>Disposition plan</h3>
            <div className="disp-bar" data-testid="disposition-bar">
              {Object.entries(inv.dispositionSummary).map(([k, v]) => (
                <div key={k} className={`disp-seg disp-${k.toLowerCase()}`} style={{ flex: v }} title={`${k}: ${v}`} />
              ))}
            </div>
            <table className="plain">
              <tbody>
                {Object.entries(inv.dispositionSummary).map(([k, v]) => (
                  <tr key={k}><td><DispositionBadge value={k as Disposition} /></td><td className="num">{v}</td></tr>
                ))}
              </tbody>
            </table>
          </section>
          {close && (
            <section className="panel" data-testid="close-health">
              <h3>KCV_DAILY_CLOSE · last 90 days</h3>
              <p><b>{close.runs90d}</b> runs · <b className={close.failed90d ? "fail-text" : ""}>{close.failed90d}</b> failed · last {close.lastStatus} {close.lastRun}</p>
              <Link to="/close">Open the nightly close chain →</Link>
            </section>
          )}
        </div>
        <section className="panel" data-testid="review-queue">
          <h3>Human review queue</h3>
          <p className="muted small">Constructs whose Oracle or PowerCenter semantics do not carry over silently.</p>
          <ul className="queue">
            {inv.reviewQueue.map((r) => {
              const decided = decisions.find((d) => d.assetKey === r.key);
              return (
                <li key={r.key} data-testid="review-item">
                  <Link to={`/inventory?open=${encodeURIComponent(r.key)}`}>{r.name}</Link>
                  <span className="muted small"> · {KIND_LABEL[r.kind]}</span>
                  <div><FlagChips flags={r.flags} /> {decided ? <span className="badge status-pass">DECIDED · {decided.disposition}</span> : <span className="badge status-pending">OPEN</span>}</div>
                </li>
              );
            })}
          </ul>
        </section>
      </div>
    </div>
  );
}
