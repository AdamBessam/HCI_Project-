import type { HeaderTexts, SessionState, UiTexts } from "../types";
import { Icon } from "../icons";
import { PartPhases, phaseLabel } from "./Journey";
import { Timer } from "./Timer";

interface Props {
  state: SessionState;
  texts: HeaderTexts;
  ui: UiTexts;
  remainingMs: number | null;
}

export default function Header({ state, texts, ui, remainingMs }: Props) {
  const step = state.step;
  const group = step.block_index ?? (step.type === "break" ? 2 : step.type === "debrief" || step.type === "done" ? 4 : 0);
  return (
    <header className="site-header">
      <div className="site-header-inner">
        <div className="session-brand">
          <span className="session-mark"><Icon name="output" size={18} /></span>
          <span>Programming study</span>
        </div>
        <ol className="session-route" aria-label="Session stages">
          {["Setup", "Part 1", "Part 2", "Part 3", "Finish"].map((item, index) => (
            <li key={item} className={index < group ? "past" : undefined} aria-current={index === group ? "step" : undefined}>
              {item}
            </li>
          ))}
        </ol>
        <div className="session-clock">
          {remainingMs !== null ? <Timer key={step.index} remainingMs={remainingMs} texts={ui} warn={step.type !== "break"} />
            : <span className="untimed">Untimed</span>}
        </div>
      </div>
      <div className="phase-bar">
        <p className="site-header-where">
          {step.block_index && <span className="site-header-part">{texts.part.replace("{n}", String(step.block_index)).replace("{total}", "3")}</span>}
          <span className="site-header-step">{phaseLabel(step, texts, state.problem?.id)}</span>
        </p>
        {step.block_index && <PartPhases step={step} />}
      </div>
    </header>
  );
}
