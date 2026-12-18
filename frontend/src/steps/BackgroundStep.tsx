// Background questions (SPEC §9). No identifying data. All answers required (marked with *).

import { useEffect, useState } from "react";
import type { BackgroundTexts, GuideTexts, SubmitAnswers, UiTexts } from "../types";
import { ChoiceButtons, FormActions, Question } from "./form";
import ConsentStep, { type StudyInformation } from "./ConsentStep";
import { useFormDraft } from "./drafts";
import { useViewHeading } from "./ReviewStep";
import GuideStep from "./GuideStep";

const MAX_YEARS = 60;

/** "2", "1.5" or "1,5" -> a number of years; null if empty or not between 0 and 60. */
function parseYears(text: string): number | null {
  const value = Number(text.trim().replace(",", "."));
  if (text.trim() === "" || !Number.isFinite(value) || value < 0 || value > MAX_YEARS) return null;
  return value;
}

interface Props {
  texts: BackgroundTexts;
  information: StudyInformation;
  token: string;
  stepIndex: number;
  guide: GuideTexts;
  ui: UiTexts;
  onSubmit: SubmitAnswers;
  mcq: boolean;
  /** The guide and the study information are views of this step: the header names the one on screen. */
  onView?: (view: "background" | "guide" | "information") => void;
}

interface BackgroundDraft {
  years: string;
  pythonLevel: number | null;
  known: Partial<Record<string, string>>;
  aiUse: string | null;
}

export default function BackgroundStep({ texts, information, token, stepIndex, guide, ui, onSubmit, mcq, onView }: Props) {
  const [{ years, pythonLevel, known, aiUse }, update] = useFormDraft<BackgroundDraft>(token, stepIndex, {
    years: "", pythonLevel: null, known: {}, aiUse: null,
  });
  const [showMissing, setShowMissing] = useState(false);
  const [view, setView] = useState<"background" | "guide" | "information">("background");
  const heading = useViewHeading(view);
  useEffect(() => onView?.(view), [view, onView]);

  const techniques = Object.entries(texts.techniques); // [key, name]
  const yearsValue = parseYears(years);
  const unknownTechniques = techniques.map(([key]) => key).filter((key) => !known[key]);
  const complete = unknownTechniques.length === 0 && (mcq ? !!known.prior_exposure : (yearsValue !== null && pythonLevel !== null && aiUse !== null));

  const levelOptions: [number, string][] = [1, 2, 3, 4, 5].map((level) => {
    if (level === 1) return [level, `1 (${texts.python_level_min})`];
    if (level === 5) return [level, `5 (${texts.python_level_max})`];
    return [level, String(level)];
  });

  function openGuide() {
    if (!complete) {
      setShowMissing(true);
      return;
    }
    setView("guide");
  }

  if (view === "information") {
    return <ConsentStep {...information} onReturn={() => setView("background")} />;
  }
  if (view === "guide") {
    const answers: Record<string, unknown> = mcq ? { prior_exposure: known.prior_exposure } : { years_programming: yearsValue, python_level: pythonLevel, ai_use: aiUse };
    for (const [key] of techniques) answers[`know_${key}`] = known[key];
    return <GuideStep texts={guide} onBack={() => setView("background")} onContinue={() => void onSubmit(answers)} />;
  }

  return (
    <section className="card form">
      <h1 tabIndex={-1} ref={heading}>{texts.title}</h1>
      <p className="muted">{texts.intro}</p>
      <p className="required-note">* {ui.required_note}</p>

      {!mcq && <>
      <Question
        label={texts.years_label}
        labelFor="years"
        missing={showMissing && yearsValue === null}
        missingText={years.trim() ? "Enter a number between 0 and 60." : ui.missing_answer}
      >
        <input
          id="years"
          className="number-input"
          type="text"
          inputMode="decimal"
          autoComplete="off"
          aria-required="true"
          aria-invalid={showMissing && yearsValue === null}
          value={years}
          onChange={(event) => update((old) => ({ ...old, years: event.target.value }))}
        />
      </Question>

      <Question label={texts.python_level_label} missing={showMissing && pythonLevel === null} missingText={ui.missing_answer}>
        <ChoiceButtons
          name="python_level"
          label={texts.python_level_label}
          options={levelOptions}
          value={pythonLevel}
          onChange={(value) => update((old) => ({ ...old, pythonLevel: value }))}
        />
      </Question>

      </>}
      <Question
        label={texts.techniques_label}
        missing={showMissing && unknownTechniques.length > 0}
        missingText={ui.missing_answer}
      >
        {techniques.map(([key, name]) => (
          <div key={key} className={showMissing && !known[key] ? "technique missing" : "technique"}>
            <span className="technique-name">{name}</span>
            <ChoiceButtons
              name={`know_${key}`}
              label={name}
              options={Object.entries(texts.familiarity_options)}
              value={known[key] ?? null}
              onChange={(value) => update((old) => ({ ...old, known: { ...old.known, [key]: value } }))}
              prefixNames
            />
          </div>
        ))}
      </Question>

      {mcq && <Question label="Have you taken part in a pilot or seen these study materials before?"
        missing={showMissing && !known.prior_exposure} missingText={ui.missing_answer}>
        <ChoiceButtons name="prior_exposure" label="Prior exposure"
          options={[["no", "No"], ["yes", "Yes"], ["unsure", "Unsure"]]}
          value={known.prior_exposure ?? null}
          onChange={(value) => update((old) => ({ ...old, known: { ...old.known, prior_exposure: value } }))} />
      </Question>}

      {!mcq && <Question label={texts.ai_use_label} missing={showMissing && aiUse === null} missingText={ui.missing_answer}>
        <ChoiceButtons
          name="ai_use"
          label={texts.ai_use_label}
          options={Object.entries(texts.ai_use_options)}
          value={aiUse}
          onChange={(value) => update((old) => ({ ...old, aiUse: value }))}
        />
      </Question>}

      <div className="consent-actions">
        <button type="button" className="secondary" onClick={() => setView("information")}>Back to study information</button>
        <FormActions
          buttonLabel={information.interactive ? "See how the session works" : "Review session guide"}
          detail={mcq ? "You’ll review the instructions before the first timer starts." : "You’ll review the instructions before the tutorial timer starts."}
          busy={false}
          warning={showMissing && !complete ? ui.answer_all : null}
          onClick={openGuide}
        />
      </div>
    </section>
  );
}
