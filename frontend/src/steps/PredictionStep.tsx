// Prediction before the post-test: how many of the 2 post-test problems the participant thinks they will
// solve completely (0, 1 or 2). Nothing is pre-selected, so that a default answer cannot anchor the choice;
// Continue stays disabled until the participant has chosen.

import { useState } from "react";
import type { PredictionTexts, SubmitAnswers, UiTexts } from "../types";
import { ChoiceButtons, FormActions } from "./form";

const CHOICES: [number, string][] = [0, 1, 2].map((value) => [value, String(value)]);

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

      <div className="prediction-choices">
        <ChoiceButtons
          name="predicted"
          label={texts.question}
          options={CHOICES}
          value={predicted}
          onChange={setPredicted}
          large
        />
      </div>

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
