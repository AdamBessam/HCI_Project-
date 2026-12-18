// The tutor during practice (multiple-choice protocols).
//
// Both conditions use this one panel: the same position, size, cards, labels, colours and type. The ONLY difference
// is which levels can be opened now: "system" opens the next level in order, "learner" opens any level. A level that
// cannot be opened yet is a locked card of the same size and weight, never a hidden or greyed-out one.
// No cooldown, no suggestion to use or avoid help, no reward. Opened hints stay readable; expanding an earlier one
// again is an explicit revisit (hint_revisited).

import { useEffect, useRef, useState } from "react";
import { requestHelp } from "../api";
import { Icon, Spinner } from "../icons";
import type { RevealedHint, TutorState, TutorTexts } from "../types";
import SceneView, { defaultPlay } from "../visuals/Scene";
import type { Scene } from "../visuals/types";

const LEVELS = [1, 2, 3, 4];

interface Props {
  token: string;
  stepIndex: number;
  tutor: TutorState;
  answers: string[];
  exerciseScene?: Scene;
  onRevisit: (level: number) => void;
  texts: TutorTexts;
  errorText: string;
  disabled: boolean;
  /** The content preview (/kit) reveals hints from a local bank instead of asking the server. */
  reveal?: (level: number) => Promise<RevealedHint[]>;
}

/** Numbered lines ("1. ...") become a list of steps; other lines stay paragraphs. */
export function HintBody({ text }: { text: string }) {
  const lines = text.split("\n").map((line) => line.trim()).filter(Boolean);
  const steps = lines.filter((line) => /^\d+[.)]\s/.test(line));
  const inline = (line: string) => line.split("`").map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part));
  if (steps.length >= 2) {
    const intro = lines.filter((line) => !/^\d+[.)]\s/.test(line));
    return (
      <>
        {intro.map((line, i) => <p key={i}>{inline(line)}</p>)}
        <ol className="hint-steps">{steps.map((line, i) => <li key={i}>{inline(line.replace(/^\d+[.)]\s/, ""))}</li>)}</ol>
      </>
    );
  }
  return <>{lines.map((line, i) => <p key={i}>{inline(line)}</p>)}</>;
}

function HintScene({ hint, exerciseScene, fresh }: { hint: RevealedHint; exerciseScene?: Scene; fresh: boolean }) {
  if (hint.focus && exerciseScene && !hint.visual) {
    return (
      <figure className="hint-figure">
        <figcaption>In this exercise</figcaption>
        <SceneView
          scene={exerciseScene}
          mode={hint.play === "spot" ? "explain" : "situation"}
          play={hint.play === "spot" ? "spot" : undefined}
          focus={hint.focus}
          size="small"
        />
      </figure>
    );
  }
  if (hint.visual) {
    const isExample = hint.level === 2 || hint.level === 3;
    const caption = hint.level === 1
      ? "In this exercise"
      : hint.level === 2
        ? "The method, in general · not this exercise"
        : hint.level === 3
          ? "Example · not this exercise"
          : "This exercise, worked through";
    return (
      <figure className={`hint-figure${isExample ? " example" : ""}`}>
        <figcaption>{caption}</figcaption>
        <SceneView
          key={`${hint.level}-${hint.play ?? "def"}`}
          scene={hint.visual}
          mode="explain"
          play={hint.play ?? defaultPlay(hint.visual)}
          options={hint.options}
          autoPlay={fresh}
          startAtEnd={!fresh}
          size="small"
        />
      </figure>
    );
  }
  if (hint.level === 4 && exerciseScene) {
    // The solution is already revealed here, so the exercise's own scene may move and show derived values.
    return (
      <figure className="hint-figure">
        <figcaption>This exercise, worked through</figcaption>
        <SceneView
          key={`sol-${hint.play ?? "def"}`}
          scene={exerciseScene}
          mode="explain"
          play={hint.play ?? defaultPlay(exerciseScene)}
          options={hint.options}
          autoPlay={fresh}
          startAtEnd={!fresh}
          size="small"
        />
      </figure>
    );
  }
  return null;
}

export default function Tutor(props: Props) {
  const { token, stepIndex, tutor, answers, exerciseScene, texts, errorText, disabled, onRevisit, reveal } = props;
  const [revealed, setRevealed] = useState(tutor.revealed);
  const [asking, setAsking] = useState<number | null>(null);
  const [failed, setFailed] = useState(false);
  const [expanded, setExpanded] = useState<number | null>(() => tutor.revealed.at(-1)?.level ?? null);
  const [fresh, setFresh] = useState<number | null>(null);
  const [flash, setFlash] = useState<number | null>(null);
  useEffect(() => {
    if (flash === null) return;
    const timer = window.setTimeout(() => setFlash(null), 700);
    return () => window.clearTimeout(timer);
  }, [flash]);
  const body = useRef<HTMLDivElement>(null);
  const opened = new Map(revealed.map((hint) => [hint.level, hint]));
  const mode = tutor.mode;
  const nextInOrder = revealed.length + 1;

  useEffect(() => {
    if (expanded === null) return;
    document.getElementById(`hint-${expanded}`)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [expanded]);

  function canOpen(level: number) {
    if (opened.has(level)) return false;
    return mode === "learner" || (mode === "system" && level === nextInOrder) || (mode === "answer_first" && level === 4);
  }

  async function open(level: number) {
    setAsking(level);
    setFailed(false);
    try {
      const result = reveal ? { revealed: await reveal(level), code: undefined } : await requestHelp(token, stepIndex, level, answers);
      setRevealed(result.revealed);
      if (result.code !== "hint_cooldown") {
        setExpanded(level);
        setFresh(level);
      }
    } catch {
      setFailed(true);
    } finally {
      setAsking(null);
    }
  }

  function toggle(level: number) {
    if (expanded === level) {
      setExpanded(null);
      return;
    }
    setExpanded(level);
    setFresh(null);
    setFlash(level);
    onRevisit(level); // reopening an opened hint is an explicit revisit
  }

  const levels = mode === "answer_first" ? [4] : LEVELS;
  const allOpen = levels.every((level) => opened.has(level));
  const activeHint = expanded !== null ? opened.get(expanded) ?? null : null;

  return (
    <aside className={`tutor${activeHint ? " has-active-hint" : ""}`} aria-label={texts.title} data-area="hints">
      <TutorHead texts={texts} mode={mode} />
      {failed && <p className="tutor-error" role="alert"><Icon name="alert" size={16} /> {errorText}</p>}

      <div className="tutor-levels" ref={body}>
        <ol>
          {levels.map((level) => {
            const hint = opened.get(level);
            const available = canOpen(level);
            const label = texts.level_labels[level];
            const detail = texts.level_details?.[level];
            const state = hint ? "opened" : available ? "available" : "locked";
            const isOpen = hint && expanded === level;
            return (
              <li key={level} className={`level ${state}${isOpen ? " expanded" : ""}${flash === level ? " flash" : ""}`} id={`hint-${level}`}>
                {hint ? (
                  <button type="button" className="level-head" aria-expanded={!!isOpen} aria-controls={`hint-body-${level}`}
                    onClick={() => toggle(level)} disabled={disabled} aria-label={`Level ${level}: ${label}. Opened. ${isOpen ? "Collapse" : "Show again"}`}>
                    <LevelHead level={level} label={label} detail={detail} />
                    <span className="level-state opened-state"><Icon name="check" size={16} /> {texts.shown}</span>
                  </button>
                ) : available ? (
                  <button type="button" className="level-head" onClick={() => void open(level)} disabled={disabled || asking !== null}
                    aria-busy={asking === level} aria-label={`Level ${level}: ${label}. ${detail ?? ""}. Open`}>
                    <LevelHead level={level} label={label} detail={detail} />
                    <span className="level-state open-state">{asking === level ? <Spinner /> : <>Open <span aria-hidden="true">→</span></>}</span>
                  </button>
                ) : (
                  <div className="level-head" role="group" aria-label={`Level ${level}: ${label}. ${(texts.locked ?? "Opens after level {n}").replace("{n}", String(nextInOrder))}`}>
                    <LevelHead level={level} label={label} detail={detail} />
                    <span className="level-state locked-state"><Icon name="lock" size={14} /> {(texts.locked ?? "Opens after level {n}").replace("{n}", String(level - 1))}</span>
                  </div>
                )}
              </li>
            );
          })}
        </ol>
        {!activeHint && (
          <p className="tutor-foot" aria-live="polite">
            {allOpen ? (mode === "answer_first" ? texts.solution_shown : texts.all_shown) : revealed.length === 0 ? texts.empty[mode] : ""}
          </p>
        )}
      </div>

      {activeHint && (
        <div className="tutor-active-hint" aria-live="polite">
          <div className="hint-body" id={`hint-body-${activeHint.level}`} tabIndex={-1}>
            <p className="hint-active-label">
              <span className="level-number" aria-hidden="true">{activeHint.level}</span>
              <strong>{texts.level_labels[activeHint.level]}</strong>
            </p>
            <HintBody text={activeHint.text} />
            <HintScene hint={activeHint} exerciseScene={exerciseScene} fresh={fresh === activeHint.level} />
          </div>
          {allOpen && (
            <p className="tutor-foot">{mode === "answer_first" ? texts.solution_shown : texts.all_shown}</p>
          )}
        </div>
      )}
    </aside>
  );
}

function LevelHead({ level, label, detail }: { level: number; label: string; detail?: string }) {
  return (
    <span className="level-text">
      <span className="level-number" aria-hidden="true">{level}</span>
      <span>
        <strong>{label}</strong>
        {detail && <span className="level-detail">{detail}</span>}
      </span>
    </span>
  );
}

/** The top of the tutor panel, the same in practice and in the tutor intro's preview. */
export function TutorHead({ texts, mode }: { texts: TutorTexts; mode: TutorState["mode"] }) {
  return (
    <>
      <header className="tutor-head">
        <span className="tutor-mark" aria-hidden="true">
          <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round"
            strokeLinejoin="round"><path d="M12 3a6 6 0 0 0-3.6 10.8c.7.5 1.1 1.3 1.1 2.2v.5h5v-.5c0-.9.4-1.7 1.1-2.2A6 6 0 0 0 12 3ZM10 20h4" /></svg>
        </span>
        <div>
          <h2 className="tutor-title">{texts.title}</h2>
          <p className="tutor-policy">{texts.availability?.[mode] ?? texts.empty[mode]}</p>
        </div>
      </header>
      <p className="tutor-note">{texts.reassurance ?? "Your answers stay editable while hints are open."}</p>
    </>
  );
}

/** The four cards as they look before any hint is opened, not clickable (tutor intro). */
export function TutorPreview({ texts, mode }: { texts: TutorTexts; mode: "system" | "learner" }) {
  return (
    <div className="tutor preview" aria-hidden="true">
      <TutorHead texts={texts} mode={mode} />
      <div className="tutor-levels">
        <ol>
          {LEVELS.map((level) => {
            const available = mode === "learner" || level === 1;
            return (
              <li key={level} className={`level ${available ? "available" : "locked"}`}>
                <div className="level-head">
                  <LevelHead level={level} label={texts.level_labels[level]} detail={texts.level_details?.[level]} />
                  {available
                    ? <span className="level-state open-state">Open <span aria-hidden="true">→</span></span>
                    : <span className="level-state locked-state"><Icon name="lock" size={14} /> {(texts.locked ?? "Opens after level {n}").replace("{n}", String(level - 1))}</span>}
                </div>
              </li>
            );
          })}
        </ol>
      </div>
    </div>
  );
}
