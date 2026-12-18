// One-question-at-a-time assessment surface for visual-mcq-v3 (and /kit schema 3 previews).
//
// Keeps the existing two-group (4 + 4) timing and server-authoritative submission model while
// giving each visual stimulus ~55-65% of the laptop viewport and the prompt + options ~35-45%.
// All scenes here are strictly situations (static, given values only; no tint, hillshade, motion or tutor).

import { useEffect, useRef } from "react";
import type { QuizQuestion } from "../types";
import SceneView from "../visuals/Scene";

const LETTERS = ["A", "B", "C", "D"];

export type QuestionNavTrigger = "initial" | "reload" | "next" | "prev" | "jump" | "review" | "keyboard";

interface Props {
  questions: QuizQuestion[];
  answers: string[];
  activeIndex: number;
  numberOffset?: number; // 0 for Group 1 (Q1-Q4), 4 for Group 2 (Q5-Q8)
  totalInAssessment?: number; // 8
  disabled: boolean;
  onChange: (index: number, value: string) => void;
  onNavigate: (nextIndex: number, trigger: QuestionNavTrigger) => void;
}

function inline(text: string) {
  return text.split("`").map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part));
}

export default function SingleQuestion({
  questions,
  answers,
  activeIndex,
  numberOffset = 0,
  totalInAssessment = 8,
  disabled,
  onChange,
  onNavigate,
}: Props) {
  const safeIndex = Math.min(Math.max(0, activeIndex), Math.max(0, questions.length - 1));
  const question = questions[safeIndex];
  const promptRef = useRef<HTMLHeadingElement>(null);
  const firstRender = useRef(true);

  // Move keyboard focus to the question heading on navigation so screen readers and keyboard
  // users land cleanly on the newly displayed question without stealing initial page focus.
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false;
      return;
    }
    promptRef.current?.focus({ preventScroll: true });
  }, [safeIndex]);

  if (!question) return null;

  const pictures = question.option_visuals?.some(Boolean) ?? false;
  const visual = question.visual;
  const globalNumber = numberOffset + safeIndex + 1;
  const layoutClass = !visual
    ? "no-visual"
    : pictures
      ? "has-profiles"
      : visual.kind === "terrain" && visual.view === "recon"
        ? "has-recon"
        : visual.kind === "image"
          ? "has-image"
          : "has-map";

  const answeredCount = answers.filter((a) => a !== "" && a !== undefined).length;

  return (
    <div className="sq-wrap">
      <div className="sq-bar">
        <nav className="sq-nav" aria-label="Questions in this group">
          {questions.map((item, idx) => {
            const num = numberOffset + idx + 1;
            const current = idx === safeIndex;
            const done = answers[idx] !== "" && answers[idx] !== undefined;
            const stateText = done ? "answered" : "unanswered";
            return (
              <button
                key={item.id ?? idx}
                type="button"
                className={`sq-pill${current ? " current" : ""}${done ? " answered" : ""}`}
                aria-current={current ? "step" : undefined}
                aria-label={`Question ${num} of ${totalInAssessment}, ${stateText}${current ? ", current" : ""}`}
                onClick={() => idx !== safeIndex && onNavigate(idx, "jump")}
              >
                <span className="sq-pill-num">{num}</span>
                <span className="sq-pill-dot" aria-hidden="true">{done ? "✓" : ""}</span>
              </button>
            );
          })}
        </nav>
        <p className="sq-progress" aria-live="polite">
          <span>Question <strong>{globalNumber}</strong> of {totalInAssessment}</span>
          <span className="sq-sep" aria-hidden="true">·</span>
          <span>{answeredCount} of {questions.length} answered in this group</span>
        </p>
      </div>

      <article className={`sq-card ${layoutClass} quiz-question${answers[safeIndex] ? " answered" : ""}`}>
        {visual && (
          <div className="sq-stage">
            <SceneView key={question.id ?? safeIndex} scene={visual} mode="situation" size="large" />
          </div>
        )}

        <div className="sq-panel">
          <div className="sq-head">
            <span className="q-number" aria-hidden="true">{globalNumber}</span>
            <h2
              ref={promptRef}
              tabIndex={-1}
              className="sq-prompt quiz-prompt"
              id={`quiz-prompt-${safeIndex}`}
            >
              {inline(question.prompt)}
            </h2>
          </div>

          <div
            className={`q-options sq-options${pictures ? " pictures" : ""}`}
            role="radiogroup"
            aria-labelledby={`quiz-prompt-${safeIndex}`}
          >
            {question.options.map((option, optionIndex) => {
              const value = question.option_ids?.[optionIndex] ?? String(optionIndex);
              const chosen = answers[safeIndex] === value;
              return (
                <label key={value} className={`option quiz-option${chosen ? " chosen" : ""}`}>
                  <input
                    type="radio"
                    name={`quiz-${safeIndex}`}
                    value={value}
                    checked={chosen}
                    disabled={disabled}
                    onChange={() => onChange(safeIndex, value)}
                  />
                  <span className="option-letter" aria-hidden="true">
                    {question.option_ids?.[optionIndex] ?? LETTERS[optionIndex]}
                  </span>
                  {pictures && question.option_visuals?.[optionIndex] && (
                    <span className="option-picture">
                      <SceneView key={`${question.id ?? safeIndex}-opt-${optionIndex}`} scene={question.option_visuals[optionIndex]!} mode="situation" size="small" />
                    </span>
                  )}
                  {option && <span className="option-text">{inline(option)}</span>}
                </label>
              );
            })}
          </div>
        </div>
      </article>
    </div>
  );
}
