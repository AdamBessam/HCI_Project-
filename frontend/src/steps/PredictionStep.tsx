import { useState } from "react";
import type { PredictionTexts, SubmitAnswers } from "../types";
import type { Transition } from "./Journey";
import { useFormDraft } from "./drafts";
import ReviewStep, { useViewHeading } from "./ReviewStep";
import { FormActions } from "./form";

interface Props {
  texts: PredictionTexts;
  token: string;
  stepIndex: number;
  transition: Transition;
  onSubmit: SubmitAnswers;
}

export default function PredictionStep({ texts, token, stepIndex, transition, onSubmit }: Props) {
  const [value, update] = useFormDraft(token, stepIndex, "");
  const [review, setReview] = useState(false);
  const heading = useViewHeading(review);
  const predicted = Number(value);
  const valid = value !== "" && Number.isInteger(predicted) && predicted >= 0 && predicted <= 100;

  if (review && valid) {
    return <ReviewStep title="Review your prediction" editLabel="Back to prediction" onEdit={() => setReview(false)}
      transition={transition} onSubmit={() => onSubmit({ predicted })}>
      <p>{texts.input_label} <strong>{predicted}%</strong></p>
    </ReviewStep>;
  }

  return (
    <section className="card narrow">
      <p className="eyebrow">Before the post-test</p>
      <h1 tabIndex={-1} ref={heading}>{texts.question}</h1>
      <p id="prediction-unit">{texts.unit_instruction}</p>
      <label className="question-label" htmlFor="predicted">{texts.input_label}</label>
      <div className="percentage-field">
        <input
          id="predicted"
          className="number-input"
          type="number"
          min={0}
          max={100}
          step={1}
          inputMode="numeric"
          aria-describedby="prediction-unit"
          value={value}
          aria-invalid={value !== "" && !valid}
          onChange={(event) => update(() => event.target.value)}
        />
        <span aria-hidden="true">%</span>
      </div>
      <FormActions
        buttonLabel="Review prediction"
        detail="You can review and edit your estimate before submitting."
        busy={false}
        disabled={!valid}
        warning={value !== "" && !valid ? "Enter a whole number between 0 and 100." : null}
        onClick={() => {
          if (!valid) return;
          setReview(true);
        }}
      />
    </section>
  );
}
