// Prediction of the post-test score: a slider from 0 to 100 in steps of 5.
// The slider starts WITHOUT a value (no visible thumb) so that a default position cannot anchor
// the answer; Continue stays disabled until the participant has chosen a value.

import { useState } from "react";
import type { PredictionTexts, SubmitAnswers, UiTexts } from "../types";
import { FormActions } from "./form";

interface Props {
  texts: PredictionTexts;
  ui: UiTexts;
  onSubmit: SubmitAnswers;
}

export default function PredictionStep({ texts, ui, onSubmit }: Props) {
  const [predicted, setPredicted] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <p className="lead">{texts.question}</p>
      <p className="muted">{texts.instruction}</p>

      <input
        type="range"
        className={predicted === null ? "slider unset" : "slider"}
        min={0}
        max={100}
        step={5}
        value={predicted ?? 50}
        aria-label={texts.score_label}
        onChange={(event) => setPredicted(Number(event.target.value))}
        // A click exactly on the middle does not change the value, so onChange would not fire.
        onPointerUp={(event) => setPredicted(Number(event.currentTarget.value))}
      />
      <div className="slider-ticks" aria-hidden="true">
        <span>0</span>
        <span>25</span>
        <span>50</span>
        <span>75</span>
        <span>100</span>
      </div>
      <p className="prediction-value">
        {texts.score_label}: <strong>{predicted === null ? "–" : predicted}</strong>
      </p>

      <FormActions
        buttonLabel={ui.continue_button}
        busy={busy}
        disabled={predicted === null}
        warning={null}
        onClick={() => {
          setBusy(true);
          void onSubmit({ predicted });
        }}
      />
    </section>
  );
}
