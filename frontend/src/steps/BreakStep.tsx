// The break between block 2 and block 3: a 2-minute countdown in the header (soft: nothing happens at 0)
// and a Continue button that is always available.

import { useState } from "react";
import type { BreakTexts, SubmitAnswers, UiTexts } from "../types";
import { FormActions } from "./form";

interface Props {
  remainingMs: number; // the header's countdown (from the server, so a refresh does not restart the break)
  texts: BreakTexts;
  ui: UiTexts;
  onSubmit: SubmitAnswers;
}

export default function BreakStep({ remainingMs, texts, ui, onSubmit }: Props) {
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <h1>{texts.title}</h1>
      <p className="lead">{texts.text}</p>
      {remainingMs === 0 && <p className="notice">{texts.over}</p>}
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
