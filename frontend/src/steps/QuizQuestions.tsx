// Multiple-choice version of a test problem (pilot amendment of 16 Dec 2026: the prefix-sums pre-test and post-test).
// Four questions, four options each. Each answer is stored like a blank: the chosen option's index ("0".."3"), so
// drafts, timeouts and submission work exactly as for code problems. Options are native radio inputs: Tab moves to
// a question and the arrow keys change the answer. No feedback on correctness is ever shown.

import { highlight } from "../highlight";
import type { QuizQuestion } from "../types";

interface Props {
  questions: QuizQuestion[];
  answers: string[];
  disabled: boolean;
  onChange: (index: number, value: string) => void;
}

/** Code-like option text (lists, prefix[...] expressions) is shown in the code font. */
function looksLikeCode(text: string) {
  return /^[\[(]|prefix\[/.test(text);
}

export default function QuizQuestions({ questions, answers, disabled, onChange }: Props) {
  return (
    <ol className="quiz">
      {questions.map((question, index) => (
        <li key={index} className="quiz-question">
          <p className="quiz-prompt" id={`quiz-prompt-${index}`}>
            {question.prompt.split("`").map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part))}
          </p>
          <div className="quiz-options" role="radiogroup" aria-labelledby={`quiz-prompt-${index}`}>
            {question.options.map((option, optionIndex) => (
              <label key={optionIndex} className={answers[index] === String(optionIndex) ? "quiz-option chosen" : "quiz-option"}>
                <input
                  type="radio"
                  name={`quiz-${index}`}
                  value={optionIndex}
                  checked={answers[index] === String(optionIndex)}
                  disabled={disabled}
                  onChange={() => onChange(index, String(optionIndex))}
                />
                <span>{looksLikeCode(option) ? <code>{highlight(option)}</code> : option}</span>
              </label>
            ))}
          </div>
        </li>
      ))}
    </ol>
  );
}
