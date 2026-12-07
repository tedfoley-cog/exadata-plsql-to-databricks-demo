import { useMemo, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { DispositionBadge, FlagChips } from "../components/Badges";
import { KIND_LABEL, useData, type Disposition, type Flag } from "../data";
import { useStore, type FieldErrors } from "../store";

const DISPOSITIONS: Disposition[] = ["CONVERT", "REPLATFORM", "REPLACE", "MIGRATE", "RETIRE"];
const EMAIL = /^[A-Za-z0-9._%+-]+@kcv\.example$/;

interface Choice { key: string; name: string; group: string; proposed: Disposition; flags: Flag[] }

export default function Decisions() {
  const { inventory: inv } = useData();
  const { decisions, saveDecision, removeDecision } = useStore();
  const [params, setParams] = useSearchParams();
  const assets = useMemo<Choice[]>(() => {
    const flagged = new Map(inv.reviewQueue.map((r) => [r.key, r.flags]));
    return inv.assets.map((a) => ({ key: a.key, name: a.name, group: KIND_LABEL[a.kind], proposed: a.disposition, flags: flagged.get(a.key) ?? [] }));
  }, [inv]);

  const initialKey = params.get("asset") ?? "";
  const [assetKey, setAssetKey] = useState(initialKey);
  const asset = assets.find((a) => a.key === assetKey);
  const existing = decisions.find((d) => d.assetKey === assetKey);
  const [disposition, setDisposition] = useState<string>(existing?.disposition ?? asset?.proposed ?? "");
  const [owner, setOwner] = useState(existing?.owner ?? "");
  const [targetDate, setTargetDate] = useState(existing?.targetDate ?? "");
  const [justification, setJustification] = useState(existing?.justification ?? "");
  const [reviewedFlags, setReviewedFlags] = useState(existing?.reviewedFlags ?? false);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [saved, setSaved] = useState<string | null>(null);
  const [filter, setFilter] = useState("");

  const pick = (key: string) => {
    setAssetKey(key);
    const a = assets.find((x) => x.key === key);
    const d = decisions.find((x) => x.assetKey === key);
    setDisposition(d?.disposition ?? a?.proposed ?? "");
    setOwner(d?.owner ?? owner);
    setTargetDate(d?.targetDate ?? targetDate);
    setJustification(d?.justification ?? "");
    setReviewedFlags(d?.reviewedFlags ?? false);
    setErrors({});
    setSaved(null);
    setParams(key ? { asset: key } : {});
  };

  const validate = (): FieldErrors => {
    const e: FieldErrors = {};
    if (!asset) e.assetKey = "Choose an asset from the inventory.";
    if (!DISPOSITIONS.includes(disposition as Disposition)) e.disposition = "Choose a disposition.";
    if (!EMAIL.test(owner.trim())) e.owner = "Owner must be a @kcv.example email address.";
    if (!/^\d{4}-\d{2}-\d{2}$/.test(targetDate)) e.targetDate = "Enter a target date (YYYY-MM-DD).";
    else if (targetDate < inv.runDate) e.targetDate = `Target date must be on or after the run date (${inv.runDate}).`;
    if (justification.trim().length < 20) e.justification = "Justification must be at least 20 characters.";
    if (asset?.flags.length && !reviewedFlags) e.reviewedFlags = "This asset has human-review flags; confirm you reviewed them.";
    return e;
  };

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    const e = validate();
    setErrors(e);
    setSaved(null);
    if (Object.keys(e).length) return;
    const serverErrors = await saveDecision({ assetKey, assetName: asset!.name, disposition: disposition as Disposition, owner: owner.trim(), targetDate, justification: justification.trim(), reviewedFlags });
    if (serverErrors) setErrors(serverErrors);
    else setSaved(`Saved decision for ${asset!.name}.`);
  };

  const err = (k: keyof FieldErrors) => errors[k] && <div className="field-error" data-testid={`error-${k}`}>{errors[k]}</div>;
  const groups = Array.from(new Set(assets.map((a) => a.group)));
  const shown = decisions.filter((d) => `${d.assetName} ${d.owner} ${d.disposition}`.toLowerCase().includes(filter.toLowerCase()));

  return (
    <div className="page" data-testid="page-decisions">
      <header className="page-head">
        <div>
          <h1>Rationalization decisions</h1>
          <p className="muted">Confirm or override the proposed disposition. Flagged assets need an explicit review sign-off.</p>
        </div>
        <div className="stat inline"><div className="stat-num" data-testid="decision-count">{decisions.length}</div><div className="muted">recorded</div></div>
      </header>
      <div className="two-col">
        <form className="panel form" onSubmit={submit} noValidate data-testid="decision-form">
          <label>Asset
            <select value={assetKey} onChange={(e) => pick(e.target.value)} data-testid="field-asset" aria-invalid={!!errors.assetKey}>
              <option value="">Select an asset…</option>
              {groups.map((g) => (
                <optgroup key={g} label={g}>
                  {assets.filter((a) => a.group === g).map((a) => <option key={a.key} value={a.key}>{a.name}{a.flags.length ? " ⚑" : ""}</option>)}
                </optgroup>
              ))}
            </select>
          </label>
          {err("assetKey")}
          {asset && (
            <div className="asset-ctx" data-testid="asset-context">
              Proposed: <DispositionBadge value={asset.proposed} /> {asset.flags.length > 0 && <FlagChips flags={asset.flags} />}
              {asset.flags.map((f) => <div key={f.flag} className="small muted">{f.flag}: {f.note}</div>)}
            </div>
          )}
          <label>Disposition
            <select value={disposition} onChange={(e) => setDisposition(e.target.value)} data-testid="field-disposition">
              <option value="">Select…</option>
              {DISPOSITIONS.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
          </label>
          {err("disposition")}
          <label>Business owner (email)
            <input type="email" value={owner} onChange={(e) => setOwner(e.target.value)} placeholder="name@kcv.example" data-testid="field-owner" />
          </label>
          {err("owner")}
          <label>Target cut-over date
            <input type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} min={inv.runDate} data-testid="field-date" />
          </label>
          {err("targetDate")}
          <label>Justification
            <textarea rows={4} value={justification} onChange={(e) => setJustification(e.target.value)} data-testid="field-justification"
              placeholder="Why this disposition? Reference run history, consumers, or parity evidence." />
            <span className="muted small">{justification.trim().length}/20 minimum</span>
          </label>
          {err("justification")}
          {asset && asset.flags.length > 0 && (
            <label className="check"><input type="checkbox" checked={reviewedFlags} onChange={(e) => setReviewedFlags(e.target.checked)} data-testid="field-reviewed" /> I reviewed the human-review flags for this asset</label>
          )}
          {err("reviewedFlags")}
          {err("body")}
          <div className="form-actions">
            <button type="submit" className="btn primary" data-testid="submit-decision">Save decision</button>
            {saved && <span className="ok" data-testid="save-ok">{saved}</span>}
          </div>
        </form>
        <section className="panel" data-testid="decision-list">
          <div className="row-between">
            <h3>Recorded</h3>
            <input className="search" type="search" placeholder="Filter…" value={filter} onChange={(e) => setFilter(e.target.value)} data-testid="decision-filter" aria-label="Filter decisions" />
          </div>
          {!shown.length && <div className="empty">No decisions yet.</div>}
          <ul className="decisions">
            {shown.map((d) => (
              <li key={d.assetKey} data-testid="decision-row">
                <div className="row-between">
                  <button className="link" onClick={() => pick(d.assetKey)}>{d.assetName}</button>
                  <DispositionBadge value={d.disposition} />
                </div>
                <div className="small muted">{d.owner} · cut-over {d.targetDate} · {d.reviewedFlags ? "flags reviewed" : "no flags"}</div>
                <div className="small">{d.justification}</div>
                <button className="link danger small" onClick={() => removeDecision(d.assetKey)} data-testid="delete-decision">Remove</button>
              </li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
