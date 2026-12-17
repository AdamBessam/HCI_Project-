// interactive-mcq-v2 explanations: a few optional choices instead of five text boxes (analysis contract).
// For each part, one reason question: why a hint was first opened, or why none was. The server says which (from
// the hint log); a part whose log is not usable gets no reason question. The preference labels follow the order
// in which the two tutors were met. Everything is optional; unanswered questions are simply not sent.

import { useState } from "react";
import { Spinner } from "../icons";
import type { ChoicePrompt, HintUse, SubmitAnswers, Texts } from "../types";
import type { Transition } from "../steps/Journey";
import { useFormDraft } from "../steps/drafts";

interface Props {
  token: string;
  stepIndex: number;
  texts: Texts["explanations"];
  hintUse: HintUse[];
  transition: Transition;
  onSubmit: SubmitAnswers;
}

function ChoiceGroup({ id, prompt, label, options, value, onChange }: {
  id: string; prompt: string; label?: string; options: ChoicePrompt["options"]; value?: string; onChange: (code: string | undefined) => void;
}) {
  return (
    <fieldset className="choice-group">
      <legend>
        {label && <span className="choice-context">{label}</span>}
        <span className="choice-prompt">{prompt}</span>
      </legend>
      <div className="chips" role="radiogroup" aria-label={prompt}>
        {options.map((option) => (
          <label key={option.code} className={value === option.code ? "chip on" : "chip"}>
            <input type="radio" name={id} value={option.code} checked={value === option.code}
              onChange={() => onChange(option.code)}
              onClick={() => value === option.code && onChange(undefined)} />
            <span>{option.label}</span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export default function Choices({ token, stepIndex, texts, hintUse, transition, onSubmit }: Props) {
  const [answers, update] = useFormDraft<Record<string, string>>(token, stepIndex, {});
  const [busy, setBusy] = useState(false);
  const set = (key: string, code: string | undefined) => update((old) => {
    const next = { ...old };
    if (code === undefined) delete next[key];
    else next[key] = code;
    return next;
  });
  const preference = texts.interface_preference!;
  // The two tutor options in the order they were met, then the others as written.
  const met = hintUse.map((use) => use.tutor);
  const preferenceOptions = [
    ...met.map((tutor) => preference.options.find((option) => option.code === tutor)).filter((o): o is NonNullable<typeof o> => !!o),
    ...preference.options.filter((option) => !met.includes(option.code as HintUse["tutor"])),
  ];
  const comment = texts.comment!;

  return (
    <section className="simple-page choices-page">
      <p className="kicker"><span>Both parts done</span><span>Optional</span></p>
      <h1>{texts.title}</h1>
      <p className="lede">{texts.intro}</p>

      {hintUse.filter((use) => use.opened !== null).map((use) => {
        const key = use.opened ? "hint_reason" : "no_hint_reason";
        const prompt = texts[key]!;
        return (
          <ChoiceGroup key={use.part} id={`part${use.part}_${key}`} label={`Part ${use.part} · ${use.title}`} prompt={prompt.text}
            options={prompt.options} value={answers[`part${use.part}_${key}`]} onChange={(code) => set(`part${use.part}_${key}`, code)} />
        );
      })}
      <ChoiceGroup id="interface_preference" prompt={preference.text} options={preferenceOptions}
        value={answers.interface_preference} onChange={(code) => set("interface_preference", code)} />

      <div className="comment-field">
        <label htmlFor="comment" className="choice-prompt">{comment.text}</label>
        <p id="comment-hint" className="field-hint">{comment.hint}</p>
        <textarea id="comment" rows={3} maxLength={comment.max_length} aria-describedby="comment-hint comment-count"
          value={answers.comment ?? ""} onChange={(event) => set("comment", event.target.value || undefined)} />
        <p id="comment-count" className="field-hint count">{(answers.comment ?? "").length} / {comment.max_length}</p>
      </div>

      <div className="page-actions">
        <p id="choices-next" className="transition-detail">{transition.detail}</p>
        <button type="button" className="primary" disabled={busy} aria-busy={busy} aria-describedby="choices-next"
          onClick={() => {
            setBusy(true);
            const data: Record<string, string> = {};
            for (const [key, value] of Object.entries(answers)) {
              if (key === "comment" ? value.trim() !== "" : true) data[key] = value;
            }
            void onSubmit(data);
          }}>
          {busy && <Spinner />}{transition.label}
        </button>
      </div>
    </section>
  );
}
