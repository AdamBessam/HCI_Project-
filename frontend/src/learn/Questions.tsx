// Multiple-choice questions, each one kept together: number, stem, scene and options in one block, so scrolling
// never separates a question from its options. Scenes here are ALWAYS situations (static, given values only).

import type { QuizQuestion } from "../types";
import SceneView from "../visuals/Scene";
import type { Scene } from "../visuals/types";

const LETTERS = ["A", "B", "C", "D"];

interface Props {
  questions: QuizQuestion[];
  answers: string[];
  disabled: boolean;
  onChange: (index: number, value: string) => void;
  numberOffset?: number; // page 2 starts at question 5
}

function inline(text: string) {
  return text.split("`").map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part));
}

export function SituationScene({ scene, label }: { scene: Scene; label?: string }) {
  return (
    <div className="q-scene">
      {label && <p className="scene-caption">{label}</p>}
      <SceneView scene={scene} mode="situation" size="medium" />
    </div>
  );
}

export default function Questions({ questions, answers, disabled, onChange, numberOffset = 0 }: Props) {
  return (
    <ol className="questions" start={numberOffset + 1}>
      {questions.map((question, index) => {
        const pictures = question.option_visuals?.some(Boolean) ?? false;
        const row4 = !pictures && question.options.length === 4 && question.options.every((option) => option.length <= 13);
        const short = !pictures && question.options.every((option) => option.length <= 26);
        const answered = answers[index] !== "" && answers[index] !== undefined;
        const isTerrainMap =
          question.visual?.kind === "terrain"
          && question.visual.view !== "recon"
          && question.visual.view !== "profile";
        const splitKind = isTerrainMap ? (pictures ? "split-profile" : "split-map") : "";
        const optionLayout = pictures ? " pictures" : (splitKind === "split-map" ? " stack" : row4 ? " row4" : short ? " grid" : "");
        return (
          <li key={question.id ?? index} className={`q-item${answered ? " answered" : ""}${splitKind ? ` has-${splitKind}` : ""} quiz-question`}>
            <div className="q-stem">
              <span className="q-number" aria-hidden="true">{numberOffset + index + 1}</span>
              <p className="q-prompt quiz-prompt" id={`quiz-prompt-${index}`}>{inline(question.prompt)}</p>
            </div>
            <div className={`q-body${splitKind ? ` ${splitKind}` : ""}`}>
              {question.visual && <SituationScene scene={question.visual} />}
              <div className={`q-options${optionLayout}`} role="radiogroup" aria-labelledby={`quiz-prompt-${index}`}>
                {question.options.map((option, optionIndex) => {
                  const value = question.option_ids?.[optionIndex] ?? String(optionIndex);
                  const chosen = answers[index] === value;
                  return (
                    <label key={value} className={`option quiz-option${chosen ? " chosen" : ""}`}>
                      <input type="radio" name={`quiz-${index}`} value={value} checked={chosen} disabled={disabled}
                        onChange={() => onChange(index, value)} />
                      <span className="option-letter" aria-hidden="true">{question.option_ids?.[optionIndex] ?? LETTERS[optionIndex]}</span>
                      {pictures && question.option_visuals?.[optionIndex] && (
                        // Option pictures are situations too: nothing in them may move or show a derived value.
                        <span className="option-picture"><SceneView scene={question.option_visuals[optionIndex]!} mode="situation" size="small" /></span>
                      )}
                      {option && <span className="option-text">{inline(option)}</span>}
                    </label>
                  );
                })}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

/** Small progress marks for the footer: one per question, filled once answered. */
export function AnsweredMarks({ answers }: { answers: string[] }) {
  const done = answers.filter((answer) => answer !== "").length;
  return (
    <span className="answered-marks">
      <span className="marks" aria-hidden="true">
        {answers.map((answer, i) => <span key={i} className={answer !== "" ? "mark on" : "mark"} />)}
      </span>
      <span>{done} of {answers.length} answered</span>
    </span>
  );
}
