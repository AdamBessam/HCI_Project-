// Questionnaire after each block (SPEC §9): the perceived-control statements of texts.json, then the
// manipulation check. All on a 1-7 scale, in a fixed
// order, all required. Raw values are sent under each item's id; reverse scoring is done in the metrics.
// Each statement is a row of 7 large buttons with the meaning of 1 and 7 written at both ends (SPEC §3.2).

import { useState } from "react";
import type { PartTransitionTexts, QuestionnaireTexts, SubmitAnswers, UiTexts } from "../types";
import type { Transition } from "./Journey";
import { useFormDraft } from "./drafts";
import ReviewStep, { useViewHeading } from "./ReviewStep";
import { FormActions, LikertScale } from "./form";

interface Props {
  texts: QuestionnaireTexts;
  token: string;
  stepIndex: number;
  domain?: string;
  ui: UiTexts;
  transition: Transition;
  onSubmit: SubmitAnswers;
  /** After Part 1 only: a pause screen between the review and saving, because saving starts the next timer. */
  pause?: PartTransitionTexts;
  /** interactive-mcq-v2: no review screen; the ratings are saved straight away (after the pause, after Part 1). */
  direct?: boolean;
  part?: number;
}

export default function QuestionnaireStep({ texts, token, stepIndex, ui, transition, onSubmit, pause, domain, direct = false, part }: Props) {
  const [answers, update] = useFormDraft<Partial<Record<string, number | string>>>(token, stepIndex, {});
  const [showMissing, setShowMissing] = useState(false);
  const [review, setReview] = useState(false);
  const [paused, setPaused] = useState(false);
  const [busy, setBusy] = useState(false);
  const heading = useViewHeading(review);
  const pauseHeading = useViewHeading(paused ? "pause" : "");

  const manip = texts.manip_check;
  const allKeys = [...texts.items.map((item) => item.id), "manip_check"];
  const missingKeys = allKeys.filter((key) => answers[key] === undefined);

  function setAnswer(key: string, value: number) {
    update((old) => ({ ...old, [key]: value }));
  }

  function openReview() {
    if (missingKeys.length > 0) {
      setShowMissing(true);
      return;
    }
    if (!direct) setReview(true);
    else if (pause) setPaused(true);
    else {
      setBusy(true);
      void onSubmit(answers);
    }
  }

  function scale(key: string, statement: string, minLabel: string, maxLabel: string) {
    return (
      <LikertScale
        key={key}
        name={key}
        statement={statement}
        minLabel={minLabel}
        maxLabel={maxLabel}
        value={typeof answers[key] === "number" ? answers[key] : null}
        onChange={(value) => setAnswer(key, value)}
        missing={showMissing && answers[key] === undefined}
        missingText={ui.missing_answer}
      />
    );
  }

  if (pause && paused) {
    return (
      <section className={direct ? "simple-page pause" : "card narrow"}>
        <p className={direct ? "kicker" : "eyebrow"}>{direct ? <span>{pause.eyebrow}</span> : pause.eyebrow}</p>
        <h1 tabIndex={-1} ref={pauseHeading}>{pause.title}</h1>
        {pause.paragraphs.map((paragraph) => <p key={paragraph}>{paragraph}</p>)}
        <p><strong>{pause.timer_note}</strong></p>
        <button type="button" className="secondary" disabled={busy} onClick={() => setPaused(false)}>
          {direct ? "Back to the ratings" : "Back to review"}
        </button>
        <FormActions
          buttonLabel={pause.button}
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

  if (review) {
    const submit = pause ? async () => setPaused(true) : () => onSubmit(answers);
    return <ReviewStep title="Review your questionnaire" editLabel="Back to questionnaire"
      onEdit={() => setReview(false)} transition={transition} onSubmit={submit}>
      <dl className="response-review">
        {texts.items.map((item) => (
          <div key={item.id}><dt>{item.text}</dt><dd>{answers[item.id]} / 7</dd></div>
        ))}
        <div><dt>{manip.question}</dt><dd>{answers.manip_check} / 7</dd></div>
        {texts.explanatory?.map((item) => (
          <div key={item.id}><dt>{item.text}</dt><dd>{answers[item.id] || "—"}</dd></div>
        ))}
      </dl>
    </ReviewStep>;
  }

  return (
    <section className={direct ? "simple-page questionnaire ratings" : "card form questionnaire"}>
      {direct
        ? <p className="kicker"><span>Part {part}</span><span>{domain}</span><span>Untimed</span></p>
        : domain && <p className="eyebrow">{domain}</p>}
      <h1 tabIndex={-1} ref={heading}>{texts.title}</h1>
      <p>{texts.intro}</p>
      <p className="required-note">{ui.required_note} <span aria-live="polite">{allKeys.length - missingKeys.length} of {allKeys.length} answered</span></p>

      {texts.items.map((item) => scale(item.id, item.text, texts.scale_min_label, texts.scale_max_label))}
      <section className="questionnaire-final">
        <h2>Your experience with the tutor</h2>
        {scale("manip_check", manip.question, manip.scale_min_label, manip.scale_max_label)}
      </section>
      {texts.explanatory?.map((item) => (
        <p key={item.id}>
          <label htmlFor={item.id}>{item.text} (optional)</label>
          <textarea id={item.id} rows={3} maxLength={2000}
            value={answers[item.id] ?? ""}
            onChange={(event) => update((old) => ({ ...old, [item.id]: event.target.value }))} />
        </p>
      ))}

      <FormActions
        buttonLabel={direct ? transition.label : "Review responses"}
        detail={direct ? transition.detail : "You can review and edit your ratings before submitting."}
        busy={busy}
        warning={showMissing && missingKeys.length > 0 ? ui.answer_all : null}
        onClick={openReview}
      />
    </section>
  );
}
