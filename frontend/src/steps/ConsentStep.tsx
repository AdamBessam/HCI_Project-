import { useState } from "react";
import { requestFullscreen } from "../protection";
import type { ConsentTexts, SubmitAnswers } from "../types";
import { useViewHeading } from "./ReviewStep";
import { FormActions } from "./form";

export interface StudyInformation {
  texts: ConsentTexts;
  participantCode: string;
  sessionKey: string;
  pilot: boolean;
  mcq: boolean;
  interactive?: boolean;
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

/** The study team's names; selecting a name shows that person's email address. */
export function StudyTeamContacts({ texts }: { texts: ConsentTexts }) {
  return (
    <div className="study-team">
      <h3>{texts.contacts_heading}</h3>
      <p className="muted">{texts.contacts_hint}</p>
      <ul>
        {texts.contacts.map((contact) => (
          <li key={contact.email}>
            <details>
              <summary>{contact.name}</summary>
              <a href={`mailto:${contact.email}`}>{contact.email}</a>
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}

type Props = StudyInformation & (
  { onSubmit: SubmitAnswers; onReturn?: never } | { onSubmit?: never; onReturn: () => void }
);

export default function ConsentStep({ texts, onSubmit, onReturn, participantCode, sessionKey, pilot, mcq, interactive = false }: Props) {
  const [busy, setBusy] = useState(false);
  const [declined, setDeclined] = useState(false);
  const [intro, activities, data, voluntary, access, rules] = texts.paragraphs;
  const heading = useViewHeading(declined);

  if (declined) {
    return <section className="card narrow completion">
      <h1 tabIndex={-1} ref={heading}>You chose to stop</h1>
      <p>No consent was submitted. You can close this tab or tell the experimenter.</p>
    </section>;
  }

  return (
    <section className="card narrow consent">
      <p className="eyebrow">{pilot ? "Pilot session" : "Before you begin"}</p>
      <h1 tabIndex={-1} ref={heading}>{texts.title}</h1>
      {onReturn && <p className="muted">You are reviewing the study information. You can stop at any time and tell the experimenter.</p>}
      <p className="lead">{intro}</p>
      <ol className="overview-route" aria-label="Session overview">
        {interactive ? (
          <>
            <li><strong>Setup</strong><span>Two questions and a short guide</span></li>
            <li><strong>Part 1</strong><span>A lesson, two short checks and practice with a tutor</span></li>
            <li><strong>Pause</strong><span>As long as you like</span></li>
            <li><strong>Part 2</strong><span>A new topic, the same rhythm, then a few choices</span></li>
          </>
        ) : mcq ? (
          <>
            <li><strong>Setup</strong><span>Background and guide</span></li>
            <li><strong>Part 1</strong><span>Tests, practice and questionnaire</span></li>
            <li><strong>Pause</strong><span>Before the second topic</span></li>
            <li><strong>Part 2</strong><span>Repeat with a new topic, then debrief</span></li>
          </>
        ) : (
          <>
            <li><strong>Setup</strong><span>Background and tutorial</span></li>
            <li><strong>Parts 1 and 2</strong><span>Programming and questionnaires</span></li>
            <li><strong>Break</strong><span>Before the last part</span></li>
            <li><strong>Part 3</strong><span>Programming and debrief</span></li>
          </>
        )}
      </ol>
      <div className="reading-sections">
        <section><h2>What you’ll do</h2><p>{activities}</p></section>
        <section><h2>What we record</h2><p>{data}</p></section>
        <section><h2>Your choice and withdrawal</h2><p>{voluntary}</p>
          <WithdrawalReference code={participantCode} sessionKey={sessionKey} />
        </section>
        <section><h2>Who can see your data</h2><p>{access}</p>
          <StudyTeamContacts texts={texts} />
        </section>
        <section><h2>During the session</h2><p>{rules}</p></section>
      </div>
      {onReturn ? (
        <div className="form-actions"><button type="button" className="secondary" onClick={onReturn}>Back to background</button></div>
      ) : <div className="consent-actions">
        <button type="button" className="secondary" disabled={busy} onClick={() => setDeclined(true)}>I don’t agree</button>
        <FormActions
          buttonLabel={texts.button}
          busy={busy}
          detail={interactive ? "Next: two quick questions. Nothing is timed yet." : mcq ? "Next, tell us how familiar you are with each topic." : "Next is an untimed questionnaire about your programming background."}
          warning={null}
          onClick={() => {
            requestFullscreen();
            setBusy(true);
            void onSubmit({ agreed: true });
          }}
        />
      </div>}
    </section>
  );
}
