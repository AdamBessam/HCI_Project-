// Debrief: explains the purpose of the study, with an optional free-text comment.

import { useState } from "react";
import type { ConsentTexts, DebriefTexts, SubmitAnswers } from "../types";
import { StudyTeamContacts, WithdrawalReference } from "./ConsentStep";
import type { Transition } from "./Journey";
import { useFormDraft } from "./drafts";
import { FormActions } from "./form";

const MAX_COMMENT_LENGTH = 2000; // same limit as the server

interface Props {
  texts: DebriefTexts;
  /** The consent texts, for the study team's contact list. */
  consentTexts: ConsentTexts;
  onSubmit: SubmitAnswers;
  transition: Transition;
  participantCode: string;
  sessionKey: string;
  token: string;
  stepIndex: number;
  mcq: boolean;
}

export default function DebriefStep({ texts, consentTexts, transition, onSubmit, participantCode, sessionKey, token, stepIndex, mcq }: Props) {
  const [answers, update] = useFormDraft<Partial<Record<string, string>>>(token, stepIndex, {});
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <p className="eyebrow">{mcq ? "Both parts complete" : "All three parts complete"}</p>
      <h1>{texts.title}</h1>
      {texts.paragraphs.map((paragraph, i) => (
        <p key={i}>{paragraph}</p>
      ))}
      <StudyTeamContacts texts={consentTexts} />
      <WithdrawalReference code={participantCode} sessionKey={sessionKey} />
      {texts.comment_label && (
        <>
          <label className="question-label" htmlFor="comment">
            {texts.comment_label}
          </label>
          <textarea
            id="comment"
            rows={4}
            maxLength={MAX_COMMENT_LENGTH}
            value={answers.comment ?? ""}
            onChange={(event) => update((old) => ({ ...old, comment: event.target.value }))}
          />
        </>
      )}
      {texts.explanatory?.map((item) => (
        <p key={item.id}>
          <label className="question-label" htmlFor={item.id}>{item.text} (optional)</label>
          <textarea id={item.id} rows={3} maxLength={MAX_COMMENT_LENGTH}
            value={answers[item.id] ?? ""}
            onChange={(event) => update((old) => ({ ...old, [item.id]: event.target.value }))} />
        </p>
      ))}
      <FormActions
        buttonLabel={transition.label}
        detail={transition.detail}
        busy={busy}
        warning={null}
        onClick={() => {
          setBusy(true);
          void onSubmit(answers);
        }}
      />
    </section>
  );
}
