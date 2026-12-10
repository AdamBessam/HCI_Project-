import { useState } from "react";
import type { PredictionTexts, SubmitAnswers, UiTexts } from "../types";
import { FormActions } from "./form";

interface Props {
  texts: PredictionTexts;
  ui: UiTexts;
  onSubmit: SubmitAnswers;
}

export default function PredictionStep({ texts, ui, onSubmit }: Props) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const predicted = Number(value);
  const valid = value !== "" && Number.isInteger(predicted) && predicted >= 0 && predicted <= 100;

  return (
    <section className="card narrow">
      <h1 className="lead">{texts.question}</h1>
      <p id="prediction-unit">{texts.unit_instruction}</p>
      <label className="question-label" htmlFor="predicted">{texts.input_label}</label>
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
        onChange={(event) => setValue(event.target.value)}
      />
      <FormActions
        buttonLabel={ui.continue_button}
        busy={busy}
        disabled={!valid}
        warning={null}
        onClick={() => {
          if (!valid) return;
          setBusy(true);
          void onSubmit({ predicted });
        }}
      />
    </section>
  );
}
