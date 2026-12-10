// The header on every participant screen (SPEC §3.2): where the participant is ("Part 1 of 3 · Practice"), the
// timer on the right for timed steps, and a thin progress bar for the whole session.
// It NEVER names the tutor version: the three versions must look the same.

import type { HeaderTexts, SessionState, UiTexts } from "../types";
import { Timer } from "./Timer";

const PARTS = 3; // one part (block) per tutor version (SPEC §5)
const PROBLEM_STEPS = ["tutorial", "pre_test", "training", "post_test"];

function fill(text: string, n: number, total: number): string {
  return text.replace("{n}", String(n)).replace("{total}", String(total));
}

/** "Part 2 of 3" inside a block, "Getting started" before part 1, "End" after part 3, nothing for the break. */
function partLabel(state: SessionState, texts: HeaderTexts): string | null {
  const step = state.step;
  if (step.block_index) return fill(texts.part, step.block_index, PARTS);
  if (step.type === "break") return null;
  return step.type === "debrief" || step.type === "done" ? texts.end : texts.start;
}

interface Props {
  state: SessionState;
  texts: HeaderTexts;
  ui: UiTexts;
  remainingMs: number | null; // null: untimed step, no timer
}

export default function Header({ state, texts, ui, remainingMs }: Props) {
  const step = state.step;
  const part = partLabel(state, texts);
  const position = step.index + 1;

  return (
    <header className="site-header">
      <div className="site-header-inner">
        <p className="site-header-where">
          {part && <span className="site-header-part">{part}</span>}
          <span className="site-header-step">{texts.steps[step.type]}</span>
        </p>
        {remainingMs !== null && (
          <Timer remainingMs={remainingMs} texts={ui} warn={PROBLEM_STEPS.includes(step.type)} />
        )}
      </div>
      <div
        className="progress"
        role="progressbar"
        aria-label={texts.progress}
        aria-valuemin={1}
        aria-valuemax={state.total_steps}
        aria-valuenow={position}
        aria-valuetext={fill(texts.progress_value, position, state.total_steps)}
      >
        <div className="progress-value" style={{ width: `${(100 * position) / state.total_steps}%` }} />
      </div>
    </header>
  );
}
