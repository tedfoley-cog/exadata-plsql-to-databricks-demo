import { useEffect, useRef } from "react";

/** Source with absolute file line numbers; `highlight` holds 1-based lines relative to the snippet. */
export function SourceView({ source, firstLine = 1, highlight = [], focus, testId = "source" }: {
  source: string; firstLine?: number; highlight?: number[]; focus?: number; testId?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const hl = new Set(highlight);
  useEffect(() => {
    const el = ref.current?.querySelector<HTMLElement>(`[data-line="${focus ?? highlight[0] ?? 0}"]`);
    if (el && ref.current) ref.current.scrollTop = el.offsetTop - 60;
  }, [focus, highlight]);
  return (
    <div className="src" ref={ref} data-testid={testId}>
      {source.split("\n").map((text, i) => (
        <div key={i} className={`src-line${hl.has(i + 1) ? " hl" : ""}${focus === i + 1 ? " focus" : ""}`} data-line={i + 1}>
          <span className="src-no">{firstLine + i}</span>
          <span className="src-text">{text || " "}</span>
        </div>
      ))}
    </div>
  );
}
