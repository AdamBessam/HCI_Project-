import { useState } from "react";
import type { PredictionTexts, SubmitAnswers } from "../types";
import type { Transition } from "./Journey";
import { FormActions } from "./form";

interface Props {
  texts: PredictionTexts;
  transition: Transition;
  onSubmit: SubmitAnswers;
}

export default function PredictionStep({ texts, transition, onSubmit }: Props) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const predicted = Number(value);
  const valid = value !== "" && Number.isInteger(predicted) && predicted >= 0 && predicted <= 100;

  return (
    <section className="card narrow">
      <p className="eyebrow">Before the post-test</p>
      <h1>{texts.question}</h1>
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
          disabled={busy}
          aria-invalid={value !== "" && !valid}
          onChange={(event) => setValue(event.target.value)}
        />
        <span aria-hidden="true">%</span>
      </div>
      <FormActions
        buttonLabel={transition.label}
        detail={transition.detail}
        busy={busy}
        disabled={!valid}
        warning={value !== "" && !valid ? "Enter a whole number between 0 and 100." : null}
        onClick={() => {
          if (!valid) return;
          setBusy(true);
          void onSubmit({ predicted });
        }}
      />
    </section>
  );
}
