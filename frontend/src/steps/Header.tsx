// The header on every participant screen (SPEC §3.2): where the participant is ("Part 1 of 3 · Practice"), the
// timer on the right for timed steps, and a thin progress bar for the whole session.
// It NEVER names the tutor version: the three versions must look the same.
// After the guide page, a "?" button next to the timer shows the guide again (GuideStep.tsx).

import type { EventLogger } from "../events";
import type { GuideTexts, HeaderTexts, SessionState, UiTexts } from "../types";
import { GuideHelpButton } from "./GuideStep";
import { Timer } from "./Timer";

const PARTS = 3; // one part (block) per tutor version (SPEC §5)
const PROBLEM_STEPS = ["tutorial", "training", "post_test"];
// No "?" before the guide page, on the guide page itself, or once the parts are over.
const NO_GUIDE_BUTTON = ["consent", "background", "guide", "debrief", "done"];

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
  guideTexts: GuideTexts;
  logger: EventLogger;
  remainingMs: number | null; // null: untimed step, no timer
}

export default function Header({ state, texts, ui, guideTexts, logger, remainingMs }: Props) {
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
        <div className="site-header-tools">
          {remainingMs !== null && (
            <Timer remainingMs={remainingMs} texts={ui} warn={PROBLEM_STEPS.includes(step.type)} />
          )}
          {!NO_GUIDE_BUTTON.includes(step.type) && (
            <GuideHelpButton texts={guideTexts} logger={logger} stepIndex={step.index} />
          )}
        </div>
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
