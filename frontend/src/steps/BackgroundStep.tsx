// Background questions (SPEC §9). No identifying data. All answers required (marked with *).

import { useState } from "react";
import type { BackgroundTexts, GuideTexts, SubmitAnswers, UiTexts } from "../types";
import { ChoiceButtons, FormActions, Question } from "./form";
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
  guide: GuideTexts;
  ui: UiTexts;
  onSubmit: SubmitAnswers;
}

export default function BackgroundStep({ texts, guide, ui, onSubmit }: Props) {
  const [years, setYears] = useState("");
  const [pythonLevel, setPythonLevel] = useState<number | null>(null);
  const [known, setKnown] = useState<Partial<Record<string, string>>>({}); // technique -> familiarity
  const [aiUse, setAiUse] = useState<string | null>(null);
  const [showMissing, setShowMissing] = useState(false);
  const [guideFor, setGuideFor] = useState<Record<string, unknown> | null>(null); // answers waiting for the guide

  const techniques = Object.entries(texts.techniques); // [key, name]
  const yearsValue = parseYears(years);
  const unknownTechniques = techniques.map(([key]) => key).filter((key) => !known[key]);
  const complete = yearsValue !== null && pythonLevel !== null && unknownTechniques.length === 0 && aiUse !== null;

  const levelOptions: [number, string][] = [1, 2, 3, 4, 5].map((level) => {
    if (level === 1) return [level, `1 (${texts.python_level_min})`];
    if (level === 5) return [level, `5 (${texts.python_level_max})`];
    return [level, String(level)];
  });

  function submit() {
    if (!complete) {
      setShowMissing(true);
      return;
    }
    const answers: Record<string, unknown> = { years_programming: yearsValue, python_level: pythonLevel, ai_use: aiUse };
    for (const [key] of techniques) answers[`know_${key}`] = known[key];
    setGuideFor(answers); // the answers are sent when the participant leaves the guide
  }

  if (guideFor) {
    return <GuideStep texts={guide} onBack={() => { setGuideFor(null); window.scrollTo(0, 0); }} onContinue={() => void onSubmit(guideFor)} />;
  }

  return (
    <section className="card form">
      <h1>{texts.title}</h1>
      <p className="muted">{texts.intro}</p>
      <p className="required-note">* {ui.required_note}</p>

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
          onChange={(event) => setYears(event.target.value)}
        />
      </Question>

      <Question label={texts.python_level_label} missing={showMissing && pythonLevel === null} missingText={ui.missing_answer}>
        <ChoiceButtons
          name="python_level"
          label={texts.python_level_label}
          options={levelOptions}
          value={pythonLevel}
          onChange={setPythonLevel}
        />
      </Question>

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
              onChange={(value) => setKnown((old) => ({ ...old, [key]: value }))}
              prefixNames
            />
          </div>
        ))}
      </Question>

      <Question label={texts.ai_use_label} missing={showMissing && aiUse === null} missingText={ui.missing_answer}>
        <ChoiceButtons
          name="ai_use"
          label={texts.ai_use_label}
          options={Object.entries(texts.ai_use_options)}
          value={aiUse}
          onChange={setAiUse}
        />
      </Question>

      <FormActions
        buttonLabel="Review session guide"
        detail="You’ll review the instructions before the tutorial timer starts."
        busy={false}
        warning={showMissing && !complete ? ui.answer_all : null}
        onClick={submit}
      />
    </section>
  );
}
