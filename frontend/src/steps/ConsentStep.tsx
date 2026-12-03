// Consent: the information text and an "I agree" button.

import { useState } from "react";
import type { ConsentTexts, SubmitAnswers } from "../types";
import { FormActions } from "./form";

export default function ConsentStep({ texts, onSubmit }: { texts: ConsentTexts; onSubmit: SubmitAnswers }) {
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <h1>{texts.title}</h1>
      {texts.paragraphs.map((paragraph, i) => (
        <p key={i}>{paragraph}</p>
      ))}
      <FormActions
        buttonLabel={texts.button}
        busy={busy}
        warning={null}
        onClick={() => {
          setBusy(true);
          void onSubmit({ agreed: true });
        }}
      />
    </section>
  );
}
