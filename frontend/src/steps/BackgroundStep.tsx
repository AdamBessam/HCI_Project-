// Background questions (SPEC §9). No identifying data. All answers required.

import { useState } from "react";
import type { BackgroundTexts, SubmitAnswers, UiTexts } from "../types";
import { ChoiceTable, FormActions, RadioGroup } from "./form";

const MAX_YEARS = 60;

/** "2", "1.5" or "1,5" -> a number of years; null if empty or not between 0 and 60. */
function parseYears(text: string): number | null {
  const value = Number(text.trim().replace(",", "."));
  if (text.trim() === "" || !Number.isFinite(value) || value < 0 || value > MAX_YEARS) return null;
  return value;
}

interface Props {
  texts: BackgroundTexts;
  ui: UiTexts;
  onSubmit: SubmitAnswers;
}

export default function BackgroundStep({ texts, ui, onSubmit }: Props) {
  const [years, setYears] = useState("");
  const [pythonLevel, setPythonLevel] = useState<number | null>(null);
  const [known, setKnown] = useState<Partial<Record<string, string>>>({}); // technique -> familiarity
  const [aiUse, setAiUse] = useState<string | null>(null);
  const [showMissing, setShowMissing] = useState(false);
  const [busy, setBusy] = useState(false);

  const techniques = Object.entries(texts.techniques); // [key, name]
  const yearsValue = parseYears(years);
  const unknownTechniques = techniques.map(([key]) => key).filter((key) => !known[key]);
  const complete = yearsValue !== null && pythonLevel !== null && unknownTechniques.length === 0 && aiUse !== null;

  const levelOptions: [number, string][] = [1, 2, 3, 4, 5].map((level) => {
    if (level === 1) return [level, `1 (${texts.python_level_min})`];
    if (level === 5) return [level, `5 (${texts.python_level_max})`];
    return [level, String(level)];
  });

  function questionClass(isMissing: boolean) {
    return showMissing && isMissing ? "question missing" : "question";
  }

  function submit() {
    if (!complete) {
      setShowMissing(true);
      return;
    }
    const answers: Record<string, unknown> = { years_programming: yearsValue, python_level: pythonLevel, ai_use: aiUse };
    for (const [key] of techniques) answers[`know_${key}`] = known[key];
    setBusy(true);
    void onSubmit(answers);
  }

  return (
    <section className="card form">
      <h1>{texts.title}</h1>
      <p className="muted">{texts.intro}</p>

      <div className={questionClass(yearsValue === null)}>
        <label className="question-label" htmlFor="years">
          {texts.years_label}
        </label>
        <input
          id="years"
          className="number-input"
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={years}
          onChange={(event) => setYears(event.target.value)}
        />
      </div>

      <div className={questionClass(pythonLevel === null)}>
        <p className="question-label">{texts.python_level_label}</p>
        <RadioGroup
          name="python_level"
          label={texts.python_level_label}
          options={levelOptions}
          value={pythonLevel}
          onChange={setPythonLevel}
        />
      </div>

      <div className={questionClass(unknownTechniques.length > 0)}>
        <p className="question-label">{texts.techniques_label}</p>
        <ChoiceTable
          rows={techniques}
          options={Object.entries(texts.familiarity_options)}
          answers={known}
          onChange={(key, value) => setKnown((old) => ({ ...old, [key]: value }))}
          missingKeys={showMissing ? unknownTechniques : []}
        />
      </div>

      <div className={questionClass(aiUse === null)}>
        <p className="question-label">{texts.ai_use_label}</p>
        <RadioGroup
          name="ai_use"
          label={texts.ai_use_label}
          options={Object.entries(texts.ai_use_options)}
          value={aiUse}
          onChange={setAiUse}
        />
      </div>

      <FormActions
        buttonLabel={ui.continue_button}
        busy={busy}
        warning={showMissing && !complete ? ui.answer_all : null}
        onClick={submit}
      />
    </section>
  );
}
