// The break between block 2 and block 3: a 2-minute countdown (soft: nothing happens at 0)
// and a Continue button that is always available.

import { useState } from "react";
import type { BreakTexts, SubmitAnswers, UiTexts } from "../types";
import { FormActions } from "./form";
import { Timer, useCountdown } from "./Timer";

interface Props {
  remainingMs: number; // from the server, so a refresh does not restart the break
  texts: BreakTexts;
  ui: UiTexts;
  onSubmit: SubmitAnswers;
}

export default function BreakStep({ remainingMs, texts, ui, onSubmit }: Props) {
  const left = useCountdown(remainingMs, () => {});
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <header className="problem-header">
        <h1>{texts.title}</h1>
        <Timer remainingMs={left} label={ui.time_left} warn={false} />
      </header>
      <p className="lead">{texts.text}</p>
      {left === 0 && <p>{texts.over}</p>}
      <FormActions
        buttonLabel={ui.continue_button}
        busy={busy}
        warning={null}
        onClick={() => {
          setBusy(true);
          void onSubmit({});
        }}
      />
    </section>
  );
}
