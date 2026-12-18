import { useId, useRef, useState } from "react";

function CopyReference({ label, value }: { label: string; value: string }) {
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [status, setStatus] = useState("");

  async function copy() {
    try {
      if (navigator.clipboard) {
        await navigator.clipboard.writeText(value);
        setStatus("Copied.");
        return;
      }
    } catch {
      // The local network page may not have clipboard permission.
    }
    input.current?.focus();
    input.current?.select();
    try {
      if (document.execCommand("copy")) {
        setStatus("Copied.");
        return;
      }
    } catch {
      // The reference is selected for manual copying.
    }
    setStatus("Text selected. Copy it using your browser or keyboard.");
  }

  return (
    <>
      <label className="question-label" htmlFor={id}>{label}</label>
      <div className="reference-field">
        <input id={id} type="text" ref={input} value={value} readOnly />
        <button type="button" className="secondary" onClick={() => void copy()}>Copy {label.toLowerCase()}</button>
      </div>
      <p className="muted" role="status">{status}</p>
    </>
  );
}

export default function CompletionStep({ message, participantCode, sessionKey }: {
  message: string;
  participantCode: string;
  sessionKey: string;
}) {
  return (
    <section className="card narrow completion">
      <span className="completion-mark" aria-hidden="true">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"
          strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
      </span>
      <h1>Session complete</h1>
      <p role="status">Your answers and any comment were saved.</p>
      <p>{message}</p>
      <div className="completion-code">
        <CopyReference label="Participant code" value={participantCode} />
      </div>
      <section className="completion-reference">
        <h2>Future contact and withdrawal</h2>
        <p>Keep this reference for future communication with the study team or for a withdrawal request under the approved study terms.</p>
        <CopyReference label="Withdrawal reference" value={sessionKey} />
      </section>
    </section>
  );
}
