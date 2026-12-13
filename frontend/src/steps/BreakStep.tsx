// The break between block 2 and block 3: a 2-minute countdown in the header (soft: nothing happens at 0)
// and a Continue button that is always available.

import { useState } from "react";
import type { BreakTexts, SubmitAnswers } from "../types";
import type { Transition } from "./Journey";
import { FormActions } from "./form";

interface Props {
  remainingMs: number; // the header's countdown (from the server, so a refresh does not restart the break)
  texts: BreakTexts;
  transition: Transition;
  onSubmit: SubmitAnswers;
}

export default function BreakStep({ remainingMs, texts, transition, onSubmit }: Props) {
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <p className="eyebrow">Parts 1 and 2 complete</p>
      <h1>{texts.title}</h1>
      <p className="lead">{texts.text}</p>
      <p><strong>{texts.next}</strong></p>
      {remainingMs === 0 && <p className="notice">{texts.over}</p>}
      <FormActions
        buttonLabel={transition.label}
        detail={transition.detail}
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
