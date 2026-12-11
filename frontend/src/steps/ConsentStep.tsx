import { useState } from "react";
import { requestFullscreen } from "../protection";
import type { ConsentTexts, SubmitAnswers } from "../types";
import { FormActions } from "./form";

interface Props {
  texts: ConsentTexts;
  onSubmit: SubmitAnswers;
  participantCode: string;
  sessionKey: string;
  pilot: boolean;
}

export function WithdrawalReference({ code, sessionKey }: { code: string; sessionKey: string }) {
  return (
    <details className="withdrawal-reference">
      <summary>Withdrawal reference</summary>
      <p>Keep this reference if you want the team to locate your records later.</p>
      <p><strong>{code}</strong> <code>{sessionKey}</code></p>
    </details>
  );
}

export default function ConsentStep({ texts, onSubmit, participantCode, sessionKey, pilot }: Props) {
  const [busy, setBusy] = useState(false);
  const [declined, setDeclined] = useState(false);
  const [intro, activities, data, voluntary, pending, rules] = texts.paragraphs;

  if (declined) {
    return <section className="card narrow completion">
      <h1>You chose to stop</h1>
      <p>No consent was submitted. You can close this tab or tell the experimenter.</p>
    </section>;
  }

  return (
    <section className="card narrow consent">
      <p className="eyebrow">{pilot ? "Pilot session" : "Before you begin"}</p>
      <h1>{texts.title}</h1>
      <p className="lead">{intro}</p>
      <ol className="overview-route" aria-label="Session overview">
        <li><strong>Setup</strong><span>Background and tutorial</span></li>
        <li><strong>Parts 1 and 2</strong><span>Programming and questionnaires</span></li>
        <li><strong>Break</strong><span>Before the last part</span></li>
        <li><strong>Part 3</strong><span>Programming and debrief</span></li>
      </ol>
      <div className="reading-sections">
        <section><h2>What you’ll do</h2><p>{activities}</p></section>
        <section><h2>What we record</h2><p>{data}</p></section>
        <section><h2>Your choice and withdrawal</h2><p>{voluntary}</p>
          <WithdrawalReference code={participantCode} sessionKey={sessionKey} />
        </section>
        <section className="draft-terms"><h2>Consent terms pending approval</h2>
          <p>{pending}</p><p>This draft is for technical review. Recruitment requires approved consent terms.</p>
        </section>
        <section><h2>During the session</h2><p>{rules}</p></section>
      </div>
      <div className="consent-actions">
        <button type="button" className="secondary" disabled={busy} onClick={() => setDeclined(true)}>I don’t agree</button>
        <FormActions
          buttonLabel={texts.button}
          busy={busy}
          detail="Next is an untimed questionnaire about your programming background."
          warning={null}
          onClick={() => {
            requestFullscreen();
            setBusy(true);
            void onSubmit({ agreed: true });
          }}
        />
      </div>
    </section>
  );
}
