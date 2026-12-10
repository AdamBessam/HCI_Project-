// Consent: the information text and an "I agree" button, which also turns on full screen (SPEC §4.1).

import { useState } from "react";
import { requestFullscreen } from "../protection";
import type { ConsentTexts, SubmitAnswers } from "../types";
import { FormActions } from "./form";

interface Props {
  texts: ConsentTexts;
  onSubmit: SubmitAnswers;
  participantCode: string;
  sessionKey: string;
}

export default function ConsentStep({ texts, onSubmit, participantCode, sessionKey }: Props) {
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <h1>{texts.title}</h1>
      {texts.paragraphs.map((paragraph, i) => (
        <p key={i}>{paragraph}</p>
      ))}
      <p>Withdrawal reference <strong>{participantCode}</strong> · <code>{sessionKey}</code></p>
      <FormActions
        buttonLabel={texts.button}
        busy={busy}
        warning={null}
        onClick={() => {
          requestFullscreen(); // must happen during the click; a refusal changes nothing
          setBusy(true);
          void onSubmit({ agreed: true });
        }}
      />
    </section>
  );
}
