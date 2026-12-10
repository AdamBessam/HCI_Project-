// Debrief: explains the purpose of the study, with an optional free-text comment.

import { useState } from "react";
import type { DebriefTexts, SubmitAnswers } from "../types";
import { FormActions } from "./form";

const MAX_COMMENT_LENGTH = 2000; // same limit as the server

interface Props {
  texts: DebriefTexts;
  onSubmit: SubmitAnswers;
  participantCode: string;
  sessionKey: string;
}

export default function DebriefStep({ texts, onSubmit, participantCode, sessionKey }: Props) {
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow">
      <h1>{texts.title}</h1>
      {texts.paragraphs.map((paragraph, i) => (
        <p key={i}>{paragraph}</p>
      ))}
      <p>Withdrawal reference <strong>{participantCode}</strong> · <code>{sessionKey}</code></p>
      <label className="question-label" htmlFor="comment">
        {texts.comment_label}
      </label>
      <textarea
        id="comment"
        rows={4}
        maxLength={MAX_COMMENT_LENGTH}
        value={comment}
        onChange={(event) => setComment(event.target.value)}
      />
      <FormActions
        buttonLabel={texts.button}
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
