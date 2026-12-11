// Questionnaire after each block (SPEC §9): the perceived-control statements of texts.json, then the
// manipulation check. All on a 1-7 scale, in a fixed
// order, all required. Raw values are sent under each item's id; reverse scoring is done in the metrics.
// Each statement is a row of 7 large buttons with the meaning of 1 and 7 written at both ends (SPEC §3.2).

import { useState } from "react";
import type { QuestionnaireTexts, SubmitAnswers, UiTexts } from "../types";
import type { Transition } from "./Journey";
import { FormActions, LikertScale } from "./form";

interface Props {
  texts: QuestionnaireTexts;
  ui: UiTexts;
  transition: Transition;
  onSubmit: SubmitAnswers;
}

export default function QuestionnaireStep({ texts, ui, transition, onSubmit }: Props) {
  const [answers, setAnswers] = useState<Partial<Record<string, number>>>({});
  const [showMissing, setShowMissing] = useState(false);
  const [busy, setBusy] = useState(false);

  const manip = texts.manip_check;
  const allKeys = [...texts.items.map((item) => item.id), "manip_check"];
  const missingKeys = allKeys.filter((key) => answers[key] === undefined);

  function setAnswer(key: string, value: number) {
    setAnswers((old) => ({ ...old, [key]: value }));
  }

  function submit() {
    if (missingKeys.length > 0) {
      setShowMissing(true);
      return;
    }
    setBusy(true);
    void onSubmit(answers);
  }

  function scale(key: string, statement: string, minLabel: string, maxLabel: string) {
    return (
      <LikertScale
        key={key}
        name={key}
        statement={statement}
        minLabel={minLabel}
        maxLabel={maxLabel}
        value={answers[key] ?? null}
        onChange={(value) => setAnswer(key, value)}
        missing={showMissing && answers[key] === undefined}
        missingText={ui.missing_answer}
      />
    );
  }

  return (
    <section className="card form questionnaire">
      <h1>{texts.title}</h1>
      <p>{texts.intro}</p>
      <p className="required-note">{ui.required_note} <span aria-live="polite">{allKeys.length - missingKeys.length} of {allKeys.length} answered</span></p>

      {texts.items.map((item) => scale(item.id, item.text, texts.scale_min_label, texts.scale_max_label))}
      <section className="questionnaire-final">
        <h2>Final question</h2>
        {scale("manip_check", manip.question, manip.scale_min_label, manip.scale_max_label)}
      </section>

      <FormActions
        buttonLabel={transition.label}
        detail={transition.detail}
        busy={busy}
        warning={showMissing && missingKeys.length > 0 ? ui.answer_all : null}
        onClick={submit}
      />
    </section>
  );
}
