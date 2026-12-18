// interactive-mcq-v2 prediction: how many of the coming final check's questions the participant expects to get right.
// A radio group 0..N with no default. The percentage is shown, never asked. Stored as {predicted_correct: k}.

import { useState } from "react";
import { Spinner } from "../icons";
import type { PredictionTexts, SubmitAnswers } from "../types";
import type { Transition } from "../steps/Journey";
import { useFormDraft } from "../steps/drafts";

interface Props {
  texts: PredictionTexts;
  items: number;
  part: number;
  token: string;
  stepIndex: number;
  transition: Transition;
  onSubmit: SubmitAnswers;
}

const percent = (k: number, n: number) => {
  const value = (100 * k) / n;
  return `${Number.isInteger(value) ? value : value.toFixed(1)}%`;
};

export default function Estimate({ texts, items, part, token, stepIndex, transition, onSubmit }: Props) {
  const [value, update] = useFormDraft<number | null>(token, stepIndex, null);
  const [busy, setBusy] = useState(false);
  const chosen = typeof value === "number" && value >= 0 && value <= items ? value : null;
  const counts = Array.from({ length: items + 1 }, (_, k) => k);

  return (
    <section className="simple-page estimate">
      <p className="kicker"><span>Part {part}</span><span>Your estimate</span><span>Untimed</span></p>
      <h1 id="estimate-question">{texts.question}</h1>
      <p className="lede" id="estimate-help">{texts.unit_instruction}</p>

      <div className="estimate-scale" style={{ gridTemplateColumns: `repeat(${items + 1}, minmax(0, 1fr))` }}>
        <span className="estimate-bar" aria-hidden="true">
          {counts.slice(1).map((k) => (
            <span key={k} className={chosen !== null && k <= chosen ? "tile on" : "tile"} style={{ gridColumn: k + 1 }} />
          ))}
        </span>
        <div className="estimate-choices" role="radiogroup" aria-labelledby="estimate-question" aria-describedby="estimate-help">
          {counts.map((k) => (
            <label key={k} className={chosen === k ? "estimate-choice chosen" : "estimate-choice"}>
              <input type="radio" name="predicted_correct" value={k} checked={chosen === k} disabled={busy}
                onChange={() => update(() => k)} />
              <span>{k}</span>
            </label>
          ))}
        </div>
      </div>

      <p className="estimate-readout" aria-live="polite">
        {chosen === null
          ? "No number chosen yet."
          : <><strong>{chosen} out of {items}</strong> <span>· {percent(chosen, items)}</span></>}
      </p>

      <div className="page-actions">
        <p id="estimate-next" className="transition-detail">{transition.detail}</p>
        <button type="button" className="primary" disabled={chosen === null || busy} aria-busy={busy} aria-describedby="estimate-next"
          onClick={() => {
            if (chosen === null) return;
            setBusy(true);
            void onSubmit({ predicted_correct: chosen });
          }}>
          {busy && <Spinner />}{transition.label}
        </button>
      </div>
    </section>
  );
}
