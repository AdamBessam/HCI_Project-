// Small screens: a centered message, and a text with (optionally) one button.

import { useState } from "react";

export function Message({ text }: { text: string }) {
  return (
    <div className="centered">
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
        <div className="actions">
          <button
            type="button"
            className="primary"
            disabled={busy}
            onClick={() => {
              setBusy(true);
              void onContinue();
            }}
          >
            {button}
          </button>
        </div>
      )}
    </section>
  );
}
