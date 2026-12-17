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
        <li key={question.id ?? index} className="quiz-question">
          <p className="quiz-prompt" id={`quiz-prompt-${index}`}>
            {question.prompt.split("`").map((part, i) => (i % 2 ? <code key={i}>{part}</code> : part))}
          </p>
          <div className="quiz-options" role="radiogroup" aria-labelledby={`quiz-prompt-${index}`}>
            {question.options.map((option, optionIndex) => {
              const value = question.option_ids?.[optionIndex] ?? String(optionIndex);
              return (
                <label key={value} className={answers[index] === value ? "quiz-option chosen" : "quiz-option"}>
                  <input
                    type="radio"
                    name={`quiz-${index}`}
                    value={value}
                    checked={answers[index] === value}
                    disabled={disabled}
                    onChange={() => onChange(index, value)}
                  />
                  <span>{!question.id && looksLikeCode(option) ? <code>{highlight(option)}</code> : option}</span>
                </label>
              );
            })}
          </div>
        </li>
      ))}
    </ol>
  );
}
