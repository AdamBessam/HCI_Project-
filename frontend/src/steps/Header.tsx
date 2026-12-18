import { useMotion } from "../visuals/motion";
import type { HeaderTexts, SessionState, UiTexts } from "../types";
import { PartPhases, phaseLabel } from "./Journey";
import { Timer } from "./Timer";

function fill(text: string, n: number, total: number): string {
  return text.replace("{n}", String(n)).replace("{total}", String(total));
}

interface Props {
  state: SessionState;
  texts: HeaderTexts;
  ui: UiTexts;
  remainingMs: number | null;
  /** Set when the topic reference is available on this step (every step of a part). */
  onOpenReference?: () => void;
  referenceOpen?: boolean;
  /** The guide is a view inside the background step: the header follows the view, not the step. */
  viewLabel?: string | null;
}

export default function Header({ state, texts, ui, remainingMs, onOpenReference, referenceOpen, viewLabel }: Props) {
  const step = state.step;
  const { reduced, setReduced } = useMotion();
  const part = step.block_index
    ? fill(texts.part, step.block_index, state.block_count ?? 3)
    : step.type === "break" ? null : step.type === "explanations" || step.type === "debrief" || step.type === "done" ? texts.end : texts.start;
  const visual = state.protocol_version === "visual-mcq-v3";
  const phase = viewLabel ?? phaseLabel(step, texts, state.problem?.id, visual);
  const position = step.index + 1;
  // v1 protocols keep their own wording and have no animations to slow down.
  const interactive = state.protocol_version === "interactive-mcq-v2" || state.protocol_version === "visual-mcq-v3";

  return (
    <header className="site-header" data-domain={step.block_index ? state.domain : undefined}>
      <div className="site-header-inner">
        <p className="site-header-where">
          <span className="site-header-meta">
            {part && <span className="site-header-part">{part}</span>}
            {step.block_index && state.domain_title && <span className="site-header-step">{phase}</span>}
          </span>
          {step.block_index && state.domain_title
            ? <span className="site-header-topic">{state.domain_title}</span>
            : <span className="site-header-step main">{phase}</span>}
        </p>
        {step.block_index && <PartPhases step={step} lesson={!!state.reference} />}
        <div className="session-tools" key={step.index}>
          {onOpenReference && (
            <button type="button" className="tool-button" aria-expanded={referenceOpen} aria-controls="reference-drawer"
              onClick={onOpenReference}>
              <svg className="icon" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor"
                strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2V5ZM8 7h7M8 11h5" /></svg>
              Reference
            </button>
          )}
          <details className="session-help">
            <summary>{interactive ? "Help" : "Session help"}</summary>
            <div className="popover">
              <p>{interactive ? "Ask the experimenter if anything is unclear." : "Ask the experimenter if you need help with the session."}</p>
              <p>You can stop at any time by closing this tab and telling the experimenter.</p>
              {remainingMs !== null && <p>The timer keeps running while this is open.</p>}
              {interactive && (
                <label className="switch">
                  <input type="checkbox" checked={reduced} onChange={(event) => setReduced(event.target.checked)} />
                  <span>Reduce motion</span>
                  <small>Animations show their result and can be stepped through instead.</small>
                </label>
              )}
            </div>
          </details>
          {remainingMs !== null && !(visual && step.type === "break")
            ? <Timer remainingMs={remainingMs} texts={ui} warn={step.type !== "break"} total={step.time_limit_s ? step.time_limit_s * 1000 : null} />
            : <span className="untimed">{visual && step.type === "break" ? "Suggested break" : "Untimed"}</span>}
        </div>
      </div>
      <div
        className="progress"
        role="progressbar"
        aria-label={texts.progress}
        aria-valuemin={1}
        aria-valuemax={state.total_steps}
        aria-valuenow={position}
        aria-valuetext={[part, phase, fill(texts.progress_value, position, state.total_steps)].filter(Boolean).join(" · ")}
      >
        <div className="progress-value" style={{ width: `${100 * position / state.total_steps}%` }} />
      </div>
    </header>
  );
}
