// Small screens: a centred message (loading, errors), and a text with (optionally) one button.

import { useState } from "react";
import { Spinner } from "../icons";
import { FormActions } from "./form";

export function Message({ text, busy = false }: { text: string; busy?: boolean }) {
  return (
    <div className="centered" role="status">
      {busy && <Spinner />}
      <p>{text}</p>
    </div>
  );
}

interface InfoStepProps {
  text: string;
  button?: string; // no button: the participant stays on this screen (e.g. "done")
  onContinue?: () => Promise<void>;
}

export function InfoStep({ text, button, onContinue }: InfoStepProps) {
  const [busy, setBusy] = useState(false);
  return (
    <section className="card narrow">
      <p className="lead">{text}</p>
      {button && onContinue && (
        <FormActions
          buttonLabel={button}
          busy={busy}
          warning={null}
          onClick={() => {
            setBusy(true);
            void onContinue();
          }}
        />
      )}
    </section>
  );
}
