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
}

export default function Header({ state, texts, ui, remainingMs }: Props) {
  const step = state.step;
  const part = step.block_index
    ? fill(texts.part, step.block_index, state.block_count ?? 3)
    : step.type === "break" ? null : step.type === "explanations" || step.type === "debrief" || step.type === "done" ? texts.end : texts.start;
  const phase = phaseLabel(step, texts, state.problem?.id);
  const position = step.index + 1;

  return (
    <header className="site-header">
      <div className="site-header-inner">
        <p className="site-header-where">
          {part && <span className="site-header-part">{part}</span>}
          <span className="site-header-step">{phase}</span>
        </p>
        {step.block_index && <PartPhases step={step} />}
        <div className="session-tools" key={step.index}>
          <details className="session-help">
            <summary>Session help</summary>
            <div className="notice">
              <p>Ask the experimenter if you need help with the session.</p>
              <p>You can stop at any time by closing this tab and telling the experimenter.</p>
              {remainingMs !== null && <p>The timer keeps running while this is open.</p>}
            </div>
          </details>
          {remainingMs !== null
            ? <Timer remainingMs={remainingMs} texts={ui} warn={step.type !== "break"} />
            : <span className="untimed">Untimed</span>}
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
