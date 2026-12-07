import { useMemo, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { DispositionBadge, FlagChips, RunBadge } from "../components/Badges";
import { DataTable, type Column } from "../components/DataTable";
import { Drawer } from "../components/Drawer";
import { SourceView } from "../components/SourceView";
import { KIND_LABEL, useData, type Asset, type Disposition } from "../data";
import { useStore } from "../store";

const TABS: { id: string; label: string; kinds: string[] }[] = [
  { id: "plsql", label: "PL/SQL & views", kinds: ["package", "trigger", "view", "mview", "type"] },
  { id: "powercenter", label: "PowerCenter", kinds: ["mapping", "workflow", "paramfile"] },
  { id: "jobs", label: "Scheduler jobs", kinds: ["job"] },
  { id: "tables", label: "Tables & sequences", kinds: ["table", "sequence"] },
];
const DISPOSITIONS: Disposition[] = ["CONVERT", "REPLATFORM", "REPLACE", "MIGRATE", "RETIRE"];

export default function Inventory() {
  const { inventory: inv } = useData();
  const { decisionFor } = useStore();
  const [params, setParams] = useSearchParams();
  const openKey = params.get("open");
  const open = inv.assets.find((a) => a.key === openKey) ?? null;
  const tab = params.get("tab") ?? TABS.find((t) => open && t.kinds.includes(open.kind))?.id ?? "plsql";
  const [disp, setDisp] = useState<string>("ALL");
  const [flaggedOnly, setFlaggedOnly] = useState(false);
  const kinds = TABS.find((t) => t.id === tab)?.kinds ?? [];
  const rows = useMemo(
    () => inv.assets.filter((a) => kinds.includes(a.kind) && (disp === "ALL" || a.disposition === disp)
      && (!flaggedOnly || a.flags.some((f) => f.severity !== "info"))),
    [inv.assets, kinds, disp, flaggedOnly],
  );
  const setTab = (id: string) => setParams({ tab: id });
  const columns: Column<Asset>[] = [
    { key: "name", label: "Name", render: (a) => <span className="mono">{a.name}</span>, sortValue: (a) => a.name },
    { key: "kind", label: "Kind", render: (a) => KIND_LABEL[a.kind] },
    { key: "file", label: "Source", render: (a) => <span className="mono small">{a.file}:{a.line}</span> },
    { key: "lines", label: "Lines", align: "right", sortValue: (a) => a.lines },
    { key: "flags", label: "Review flags", render: (a) => <FlagChips flags={a.flags} />, sortValue: (a) => a.flags.filter((f) => f.severity !== "info").length },
    ...(tab === "jobs" || tab === "powercenter"
      ? [{ key: "runs", label: "Runs 90d / failed", align: "right" as const, render: (a: Asset) => (a.runs ? `${a.runs.runs90d} / ${a.runs.failed90d}` : "—"), sortValue: (a: Asset) => a.runs?.runs90d ?? -1 }]
      : []),
    { key: "disposition", label: "Disposition", render: (a) => {
      const d = decisionFor(a.key);
      return <><DispositionBadge value={d?.disposition ?? a.disposition} />{d && <span className="small muted"> decided</span>}</>;
    }, sortValue: (a) => a.disposition },
  ];
  return (
    <div className="page" data-testid="page-inventory">
      <header className="page-head">
        <div>
          <h1>Estate inventory</h1>
          <p className="muted">Parsed from <span className="mono">oracle/</span>, <span className="mono">informatica/</span> and <span className="mono">legacy_ops/</span>. Click a row for source, dependencies and run history.</p>
        </div>
      </header>
      <div className="tabs" role="tablist">
        {TABS.map((t) => (
          <button key={t.id} role="tab" aria-selected={t.id === tab} className={`tab${t.id === tab ? " active" : ""}`} onClick={() => setTab(t.id)} data-testid={`tab-${t.id}`}>
            {t.label}<span className="tab-count">{inv.assets.filter((a) => t.kinds.includes(a.kind)).length}</span>
          </button>
        ))}
      </div>
      <div className="filters">
        <label>Disposition{" "}
          <select value={disp} onChange={(e) => setDisp(e.target.value)} data-testid="filter-disposition">
            <option value="ALL">All</option>
            {DISPOSITIONS.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
        <label className="check"><input type="checkbox" checked={flaggedOnly} onChange={(e) => setFlaggedOnly(e.target.checked)} data-testid="filter-flagged" /> Needs review only</label>
      </div>
      <DataTable rows={rows} columns={columns} rowKey={(a) => a.key} testId="asset-table" onRowClick={(a) => setParams({ tab, open: a.key })}
        search={(a) => `${a.name} ${a.file} ${a.reads.join(" ")} ${a.writes.join(" ")} ${a.flags.map((f) => f.flag).join(" ")}`} />
      {open && <AssetDrawer asset={open} onClose={() => setParams({ tab })} />}
    </div>
  );
}

function Refs({ label, items }: { label: string; items: string[] }) {
  return <><dt>{label}</dt><dd className="mono small">{items.length ? items.join(", ") : "—"}</dd></>;
}

function AssetDrawer({ asset: a, onClose }: { asset: Asset; onClose: () => void }) {
  const [focus, setFocus] = useState<number | undefined>(a.flags[0]?.lines[0]);
  const { decisionFor } = useStore();
  const decision = decisionFor(a.key);
  const subs = (a.meta.subprograms as { name: string; type: string; line: number; lines: number; recursive: boolean }[] | undefined) ?? [];
  const transforms = (a.meta.transformations as { name: string; type: string }[] | undefined) ?? [];
  const sessions = (a.meta.sessions as { name: string; mapping: string }[] | undefined) ?? [];
  const highlight = a.flags.filter((f) => f.severity !== "info").flatMap((f) => f.lines);
  return (
    <Drawer title={a.name} subtitle={`${KIND_LABEL[a.kind]} · ${a.file}:${a.line}`} onClose={onClose}>
      <div className="row-between"><DispositionBadge value={a.disposition} /><span className="small muted">{a.reason}</span></div>
      {a.target && <div className="asset-ctx" data-testid="drawer-target">Databricks target: <b className="mono">{a.target}</b></div>}
      {decision && <div className="decision-note" data-testid="drawer-decision">Decided {decision.disposition} by {decision.owner} · cut-over {decision.targetDate}</div>}
      <dl className="kv">
        <Refs label="Reads" items={a.reads} /><Refs label="Writes" items={a.writes} />
        <Refs label="Calls" items={a.calls} /><Refs label="Called by" items={a.calledBy} />
      </dl>
      {a.flags.length > 0 && (
        <>
          <h4>Flags</h4>
          <ul className="queue" data-testid="drawer-flags">
            {a.flags.map((f) => (
              <li key={f.flag}>
                <span className={`chip sev-${f.severity}`}>{f.flag}</span>{" "}
                {f.lines.slice(0, 6).map((l) => (
                  <button key={l} className="link small mono" onClick={() => setFocus(l)} data-testid="flag-line">L{a.line + l - 1}</button>
                )).reduce<ReactNode[]>((acc, el, i) => (i ? [...acc, " ", el] : [el]), [])}
                <div className="small muted">{f.note}</div>
              </li>
            ))}
          </ul>
        </>
      )}
      {subs.length > 0 && (
        <><h4>Subprograms</h4>
          <table className="plain small" data-testid="drawer-subprograms"><tbody>
            {subs.map((s) => (
              <tr key={s.name}><td><button className="link mono" onClick={() => setFocus(s.line)}>{s.name}</button></td><td className="muted">{s.type}</td>
                <td className="num">{s.lines} lines</td><td>{s.recursive && <span className="chip sev-high">RECURSIVE</span>}</td></tr>
            ))}
          </tbody></table></>
      )}
      {transforms.length > 0 && (
        <><h4>Transformations</h4><div className="chips">{transforms.map((t) => <span key={t.name} className="chip sev-info" title={t.type}>{t.name}</span>)}</div></>
      )}
      {sessions.length > 0 && (
        <><h4>Sessions</h4><div className="small mono">{sessions.map((s) => `${s.name} → ${s.mapping}`).join(" · ")}</div></>
      )}
      {a.consumers.length > 0 && (
        <><h4>Downstream consumers</h4>
          <table className="plain small" data-testid="drawer-consumers"><tbody>
            {a.consumers.map((c) => <tr key={c.name}><td>{c.name}</td><td className="muted">{c.type}</td><td>{c.owner}</td><td className="num">{c.access90d} reads/90d</td></tr>)}
          </tbody></table></>
      )}
      {a.runs && (
        <><h4>Run history</h4>
          <div className="small" data-testid="drawer-runs">{a.runs.runs90d} runs in 90 days · {a.runs.failed90d} failed · last <RunBadge value={a.runs.lastStatus} /> {a.runs.lastRun}</div>
          {a.runs.lastInfo && <div className="small mono muted">{a.runs.lastInfo}</div>}</>
      )}
      <h4>Source</h4>
      <SourceView source={a.source} firstLine={a.line} highlight={highlight} focus={focus} />
      <div className="drawer-actions">
        <Link className="btn primary" to={`/decisions?asset=${encodeURIComponent(a.key)}`} data-testid="drawer-decide">Record decision</Link>
        <Link className="btn" to={`/lineage?focus=${encodeURIComponent(a.key)}`} data-testid="drawer-lineage">Trace lineage</Link>
        {["CONVERT", "REPLATFORM"].includes(a.disposition) && <Link className="btn" to={`/conversion?asset=${encodeURIComponent(a.key)}`}>Conversion</Link>}
      </div>
    </Drawer>
  );
}
