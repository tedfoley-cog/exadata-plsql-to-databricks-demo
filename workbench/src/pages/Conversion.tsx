import { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { DispositionBadge, FlagChips, StatusBadge } from "../components/Badges";
import { SourceView } from "../components/SourceView";
import { KIND_LABEL, useData } from "../data";

const CONVERTED = /^databricks\/pipelines\/transformations\//;

export default function Conversion() {
  const data = useData();
  const inv = data.inventory;
  const legacy = inv.assets.filter((a) => ["CONVERT", "REPLATFORM"].includes(a.disposition) && a.kind !== "paramfile");
  const [params, setParams] = useSearchParams();
  const key = params.get("asset") ?? "package:PKG_WARRANTY";
  const asset = legacy.find((a) => a.key === key) ?? legacy[0];
  const [view, setView] = useState<"code" | "landing">(params.get("view") === "landing" ? "landing" : "code");
  const converted = data.targetFiles.filter((f) => CONVERTED.test(f.path) && !f.path.endsWith("_placeholder.sql"));
  const targets: string[] = (asset?.target ?? "").match(/\b(?:gold|silver|bronze)_\w+/g) ?? [];
  const relevant = useMemo(() => converted.filter((f) => targets.some((t) => f.content.includes(t)) || f.content.includes(asset?.id ?? "\u0000")),
    [converted, targets.join(","), asset?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const [filePath, setFilePath] = useState<string | null>(null);
  const others = data.targetFiles.filter((f) => !converted.includes(f));
  const file = data.targetFiles.find((f) => f.path === filePath) ?? relevant[0] ?? null;
  const recon = data.reconciliation?.outputs.filter((o) => targets.includes(o.target)) ?? [];
  const highlight = asset ? asset.flags.filter((f) => f.severity !== "info").flatMap((f) => f.lines) : [];
  return (
    <div className="page" data-testid="page-conversion">
      <header className="page-head">
        <div>
          <h1>Conversion</h1>
          <p className="muted">Legacy PL/SQL or PowerCenter on the left; the Lakeflow declarative pipeline code that replaces it on the right.</p>
        </div>
        <div className="seg" role="tablist">
          <button className={view === "code" ? "active" : ""} onClick={() => setView("code")} data-testid="view-code">Code</button>
          <button className={view === "landing" ? "active" : ""} onClick={() => setView("landing")} data-testid="view-landing">Landing files</button>
        </div>
      </header>
      {view === "landing" ? <Landing /> : (
        <>
          <div className="panel">
            <div className="row-between">
              <label>Legacy asset{" "}
                <select value={asset?.key} onChange={(e) => { setParams({ asset: e.target.value }); setFilePath(null); }} data-testid="asset-select">
                  {legacy.map((a) => <option key={a.key} value={a.key}>{KIND_LABEL[a.kind]} · {a.name}</option>)}
                </select>
              </label>
              <div>{asset && <DispositionBadge value={asset.disposition} />} {recon.map((r) => <StatusBadge key={r.name} value={r.status} />)}</div>
            </div>
            {asset && <div className="small">→ <b className="mono">{asset.target ?? "—"}</b> <FlagChips flags={asset.flags} /></div>}
          </div>
          <div className="two-col">
            <section className="panel">
              <h3>Legacy · <span className="mono">{asset?.file}</span></h3>
              {asset && <SourceView source={asset.source} firstLine={asset.line} highlight={highlight} testId="legacy-source" />}
            </section>
            <section className="panel" data-testid="target-panel">
              <h3>Databricks</h3>
              {converted.length === 0 ? (
                <div className="empty" data-testid="conversion-empty">
                  Nothing converted yet. <span className="mono">databricks/pipelines/transformations/</span> only holds the day-zero placeholder.
                  The bronze readers for the Exadata snapshot and the two landing feeds are in place.
                </div>
              ) : relevant.length === 0 && !filePath ? (
                <div className="empty" data-testid="conversion-none">No converted file references {targets.join(", ") || asset?.id} yet.</div>
              ) : null}
              <div className="file-list">
                {[...relevant, ...converted.filter((f) => !relevant.includes(f)), ...others].map((f) => (
                  <button key={f.path} className={`file${relevant.includes(f) ? " rel" : ""}${file?.path === f.path ? " active" : ""}`} onClick={() => setFilePath(f.path)} data-testid="target-file">
                    {f.path.replace(/^databricks\//, "")}
                  </button>
                ))}
              </div>
              {file && <SourceView source={file.content} testId="target-source" />}
            </section>
          </div>
          <section className="panel" data-testid="pipeline-flows">
            <h3>Last local pipeline run {data.pipeline.ok === null ? "— not run" : data.pipeline.ok ? "· COMPLETED" : "· FAILED"} {data.pipeline.seconds ? <span className="muted small">{data.pipeline.seconds}s</span> : null}</h3>
            <div className="chips">
              {data.pipeline.flows.map((f) => <span key={f.table} className={`chip ${f.table.startsWith("gold_") ? "sev-review" : "sev-info"}`} title={f.state}>{f.table}</span>)}
            </div>
            {data.pipeline.errors?.map((e, i) => <pre key={i} className="code">{e}</pre>)}
          </section>
        </>
      )}
    </div>
  );
}

function Landing() {
  const { landing } = useData();
  return (
    <div className="page" data-testid="landing">
      {landing.map((f) => (
        <section className="panel" key={f.file}>
          <h3 className="mono">{f.file} <span className="muted small">{f.total} lines incl. trailer</span></h3>
          <div className="mini-table">
            <table><thead><tr>{f.header.map((h) => <th key={h}>{h}</th>)}</tr></thead>
              <tbody>
                {f.rows.map((r, i) => <tr key={i}>{r.map((c, j) => <td key={j} className="mono">{c === "" ? <span className="muted">∅</span> : c}</td>)}</tr>)}
                {f.tail && <tr className="tail"><td colSpan={f.header.length} className="mono">… {f.tail.join(f.file.startsWith("DLR_") ? ";" : ",")}</td></tr>}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}
