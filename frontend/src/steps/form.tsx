// Building blocks for the question screens (SPEC §3.2). Answers look like large buttons, but underneath they are
// native radio inputs: Tab moves to a question, the arrow keys change the answer, and screen readers read them as
// a choice. Every question is required; a missing answer is marked with a colour AND a sentence.

import type { ReactNode } from "react";
import { Icon, Spinner } from "../icons";

type Value = string | number;

interface ChoiceButtonsProps<V extends Value> {
  name: string;
  label: string; // the question: the group's name for screen readers
  options: [V, string][]; // [value sent to the server, label shown]
  value: V | null;
  onChange: (value: V) => void;
  prefixNames?: boolean; // name each choice "question: answer" (several groups with the same answers)
  large?: boolean; // bigger buttons (the prediction)
}

/** One question's answers, side by side. */
export function ChoiceButtons<V extends Value>(props: ChoiceButtonsProps<V>) {
  const { name, label, options, value, onChange, prefixNames = false, large = false } = props;
  return (
    <div className={large ? "choices large" : "choices"} role="radiogroup" aria-label={label} aria-required="true">
      {options.map(([optionValue, optionLabel]) => (
        <label key={String(optionValue)} className="choice">
          <input
            type="radio"
            name={name}
            checked={value === optionValue}
            aria-label={prefixNames ? `${label}: ${optionLabel}` : undefined}
            onChange={() => onChange(optionValue)}
          />
          <span>{optionLabel}</span>
        </label>
      ))}
    </div>
  );
}

interface QuestionProps {
  label: string;
  labelFor?: string; // the id of a text input (otherwise the label is a paragraph above the choices)
  missing: boolean; // show it as unanswered
  missingText: string;
  children: ReactNode;
}

/** A required question: its label with a * mark, the answer, and "Please answer this question." when missing. */
export function Question({ label, labelFor, missing, missingText, children }: QuestionProps) {
  const mark = (
    <span className="required" aria-hidden="true">
      {" "}*
    </span>
  );
  return (
    <div className={missing ? "question missing" : "question"}>
      {labelFor ? (
        <label className="question-label" htmlFor={labelFor}>
          {label}
          {mark}
        </label>
      ) : (
        <p className="question-label">
          {label}
          {mark}
        </p>
      )}
      {children}
      {missing && (
        <p className="missing-answer">
          <Icon name="alert" size={16} /> {missingText}
        </p>
      )}
    </div>
  );
}

const SCALE = [1, 2, 3, 4, 5, 6, 7];

interface LikertProps {
  name: string; // the answer's key (e.g. pc_1)
  statement: string;
  minLabel: string; // what 1 means
  maxLabel: string; // what 7 means
  value: number | null;
  onChange: (value: number) => void;
  missing: boolean;
  missingText: string;
}

/** A 1-7 statement: seven large buttons with the meaning of both ends written next to them. */
export function LikertScale({ name, statement, minLabel, maxLabel, value, onChange, missing, missingText }: LikertProps) {
  return (
    <Question label={statement} missing={missing} missingText={missingText}>
      <div className="likert-row">
        <span className="likert-end" aria-hidden="true">
          <b>1</b> {minLabel}
        </span>
        <div
          className="choices likert-options"
          role="radiogroup"
          aria-label={statement}
          aria-describedby={`${name}-ends`}
          aria-required="true"
        >
          {SCALE.map((n) => (
            <label key={n} className="choice">
              <input
                type="radio"
                name={name}
                checked={value === n}
                aria-label={`${statement}: ${n}`}
                onChange={() => onChange(n)}
              />
              <span>{n}</span>
            </label>
          ))}
        </div>
        <span className="likert-end" aria-hidden="true">
          <b>7</b> {maxLabel}
        </span>
      </div>
      <p id={`${name}-ends`} className="sr-only">
        1 = {minLabel}, 7 = {maxLabel}
      </p>
    </Question>
  );
}

interface FormActionsProps {
  buttonLabel: string;
  busy: boolean; // true after the click, until the next screen appears
  detail?: string;
  warning: string | null; // e.g. "Please answer every question"
  disabled?: boolean;
  onClick: () => void;
}

/** The warning (if any) and the button at the bottom of a screen; a spinner while the server answers. */
export function FormActions({ buttonLabel, busy, warning, detail, disabled = false, onClick }: FormActionsProps) {
  return (
    <div className="form-actions">
      {warning && (
        <p className="missing-note" role="alert">
          <Icon name="alert" size={16} /> {warning}
        </p>
      )}
      {detail && <p className="transition-detail" id="form-next">{detail}</p>}
      <button
        type="button"
        className="primary"
        aria-describedby={detail ? "form-next" : undefined}
        disabled={busy || disabled}
        aria-busy={busy}
        onClick={(event) => {
          const section = event.currentTarget.closest("section.card");
          onClick();
          requestAnimationFrame(() => section?.querySelector<HTMLElement>(".missing input")?.focus());
        }}
      >
        {busy && <Spinner />}
        {buttonLabel}
      </button>
    </div>
  );
}
