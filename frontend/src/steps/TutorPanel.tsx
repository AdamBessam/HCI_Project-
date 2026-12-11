// All three versions use the same tutor panel and stored hint cards.
import { useEffect, useRef, useState } from "react";
import { requestHelp } from "../api";
import { highlight } from "../highlight";
import { Icon, Spinner } from "../icons";
import type { TutorState, TutorTexts } from "../types";
import { HintText } from "./RichText";
import { useStepCountdown } from "./Timer";

const LEVELS = [1, 2, 3, 4];
const FULL_SOLUTION = 4;

interface Props {
  token: string;
  stepIndex: number;
  tutor: TutorState; // mode + hints already shown (restored after a refresh)
  answers: string[]; // current blanks for the event log
  texts: TutorTexts;
  errorText: string;
  disabled: boolean; // true once the problem is being submitted
}

export default function TutorPanel(props: Props) {
  const { token, stepIndex, tutor, answers, texts, errorText, disabled } = props;
  const [{ revealed, cooldown }, setTutor] = useState(tutor);
  const [asking, setAsking] = useState<number | null>(null); // the level being loaded
  const [failed, setFailed] = useState(false);
  const [newest, setNewest] = useState<number | null>(null); // the level shown last (highlighted)
  const newestCard = useRef<HTMLElement>(null);

  const shown = new Set(revealed.map((hint) => hint.level));
  const busy = disabled || asking !== null;
  const waitMs = useStepCountdown(cooldown.available_at_ms, cooldown.remaining_ms || null) ?? 0;
  const waiting = waitMs > 0;

  useEffect(() => {
    if (newest === null) return;
    const card = newestCard.current;
    const region = card?.parentElement;
    if (card && region && region.scrollHeight > region.clientHeight) {
      region.scrollTop += card.getBoundingClientRect().top - region.getBoundingClientRect().top;
    }
  }, [newest]);

  async function ask(level: number) {
    setAsking(level);
    setFailed(false);
    try {
      const result = await requestHelp(token, stepIndex, level, answers);
      setTutor(result);
      if (result.code !== "hint_cooldown") setNewest(level);
    } catch {
      setFailed(true);
    } finally {
      setAsking(null);
    }
  }

  let controls;
  if (tutor.mode === "learner") {
    controls = (
      <ul className="level-list">
        {LEVELS.map((level) => (
          <li key={level}>
            <button
              type="button"
              className={shown.has(level) ? "level-button shown" : "level-button"}
              disabled={busy || shown.has(level) || waiting}
              aria-busy={asking === level}
              onClick={() => ask(level)}
            >
              <span className="level-number" aria-hidden="true">
                {level}
              </span>
              <span className="level-name">{texts.level_labels[level]}</span>
              {asking === level && <Spinner />}
              {shown.has(level) && (
                <span className="level-status">
                  <Icon name="check" size={16} /> {texts.shown}
                </span>
              )}
            </button>
          </li>
        ))}
      </ul>
    );
  } else {
    const answerFirst = tutor.mode === "answer_first";
    const nextLevel = answerFirst ? FULL_SOLUTION : revealed.length + 1;
    const finished = shown.has(FULL_SOLUTION);
    controls = (
      <>
        <button
          type="button"
          className="primary tutor-ask"
          disabled={busy || finished || waiting}
          aria-busy={asking !== null}
          onClick={() => ask(nextLevel)}
        >
          {asking !== null && <Spinner />}
          {answerFirst ? "Show full solution" : "Show next hint"}
        </button>
        {finished && <p className="tutor-note">{answerFirst ? texts.solution_shown : texts.all_shown}</p>}
        {!answerFirst && !finished && <p className="tutor-note">Next: {texts.level_labels[nextLevel]}</p>}
      </>
    );
  }

  return (
    <aside className="card tutor" aria-label={texts.title} data-area="hints">
      <header className="tutor-heading">
        <h2 className="tutor-title">{texts.title}</h2><span>Optional</span>
      </header>
      <div className="tutor-controls">{controls}</div>
      {waiting && <p className="tutor-note tutor-cooldown" role="timer" aria-label="Time until another hint is available">
        <Icon name="clock" size={16} /> Another hint available in <strong>{Math.ceil(waitMs / 1000)} s</strong>
      </p>}
      <span className="sr-only" role="status">
        {waiting ? "You can keep working while you wait for another hint." :
          cooldown.available_at_ms !== null ? "Another hint is now available on request." : ""}
      </span>
      {failed && (
        <p className="tutor-error" role="alert">
          <Icon name="alert" size={16} /> {errorText}
        </p>
      )}
      <div className="tutor-hints" aria-live="polite">
        {revealed.length === 0 && <p className="empty-state">{texts.empty[tutor.mode]}</p>}
        {revealed.map((hint) => (
          <article
            key={hint.level}
            ref={hint.level === newest ? newestCard : undefined}
            className={hint.level === newest ? "hint newest" : "hint"}
          >
            <h3>
              <span className="hint-level">{texts.level.replace("{n}", String(hint.level))}</span>
              {texts.level_labels[hint.level]}
            </h3>
            {hint.level === FULL_SOLUTION ? <pre className="hint-code">{highlight(hint.text)}</pre> : <HintText text={hint.text} />}
          </article>
        ))}
      </div>
    </aside>
  );
}
