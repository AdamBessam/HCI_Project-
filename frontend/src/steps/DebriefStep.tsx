// Debrief: explains the purpose of the study, with an optional free-text comment.

import { useState } from "react";
import type { DebriefTexts, SubmitAnswers } from "../types";
import { WithdrawalReference } from "./ConsentStep";
import type { Transition } from "./Journey";
import { useFormDraft } from "./drafts";
import { FormActions } from "./form";

const MAX_COMMENT_LENGTH = 2000; // same limit as the server

interface Props {
  texts: DebriefTexts;
  onSubmit: SubmitAnswers;
  transition: Transition;
  participantCode: string;
  sessionKey: string;
  token: string;
  stepIndex: number;
}

export default function DebriefStep({ texts, transition, onSubmit, participantCode, sessionKey, token, stepIndex }: Props) {
  const [comment, updateComment] = useFormDraft(token, stepIndex, "");
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <p className="eyebrow">All three parts complete</p>
      <h1>{texts.title}</h1>
      {texts.paragraphs.map((paragraph, i) => (
        <p key={i}>{paragraph}</p>
      ))}
      <WithdrawalReference code={participantCode} sessionKey={sessionKey} />
      <label className="question-label" htmlFor="comment">
        {texts.comment_label}
      </label>
      <textarea
        id="comment"
        rows={4}
        maxLength={MAX_COMMENT_LENGTH}
        value={comment}
        onChange={(event) => updateComment(() => event.target.value)}
      />
      <FormActions
        buttonLabel={transition.label}
        detail={transition.detail}
        busy={busy}
        warning={null}
        onClick={() => {
          setBusy(true);
          void onSubmit({ comment });
        }}
      />
    </section>
  );
}
