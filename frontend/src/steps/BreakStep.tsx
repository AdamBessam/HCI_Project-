// A soft, suggested break between parts (e.g., 2 minutes halfway through visual-mcq-v3, or between blocks 2 and 3
// in paper-aligned-v1). Authoritative server timestamps drive remainingMs so refreshes restore the true remaining time.
// Never auto-advances at 00:00 and never blocks early continuation.

import { useState } from "react";
import type { BreakTexts, SubmitAnswers } from "../types";
import type { Transition } from "./Journey";
import { FormActions } from "./form";

interface Props {
  remainingMs: number;
  totalMs?: number | null;
  interactive?: boolean;
  texts: BreakTexts;
  transition: Transition;
  onSubmit: SubmitAnswers;
}

function formatMMSS(ms: number): string {
  const totalSeconds = Math.ceil(Math.max(0, ms) / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
}

export default function BreakStep({ remainingMs, totalMs, interactive = false, texts, transition, onSubmit }: Props) {
  const [busy, setBusy] = useState(false);
  const finished = remainingMs <= 0;
  const elapsedFraction = totalMs && totalMs > 0 ? Math.min(1, Math.max(0, 1 - remainingMs / totalMs)) : 1;

  return (
    <section className={interactive ? "simple-page break-card" : "card narrow break-card"}>
      <p className={interactive ? "kicker" : "eyebrow"}>
        {interactive ? <span>Part 1 complete</span> : "Parts 1 and 2 complete"}
      </p>
      <h1>{texts.title}</h1>
      <p className="lead">{texts.text}</p>

      <div className={`break-timer${finished ? " ready" : ""}`} role="status" aria-live="off">
        <span className="break-clock" aria-label={`Suggested break remaining: ${formatMMSS(remainingMs)}`}>
          {formatMMSS(remainingMs)}
        </span>
        <div className="break-meter" aria-hidden="true">
          <div className="break-meter-fill" style={{ width: `${(elapsedFraction * 100).toFixed(1)}%` }} />
        </div>
        <p className="break-caption">
          {finished
            ? texts.over
            : "Suggested 2-minute break · you can continue whenever you're ready."}
        </p>
      </div>

      <p className="break-next">{texts.next}</p>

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
