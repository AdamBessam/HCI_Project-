// Questionnaire after each block (SPEC §9): the perceived-control statements of texts.json, then the
// manipulation check (only when the server says ASK_MANIP_CHECK is on). All on a 1-7 scale, in a fixed
// order, all required. Raw values are sent under each item's id; reverse scoring is done in the metrics.

import { useState } from "react";
import type { QuestionnaireTexts, SubmitAnswers, UiTexts } from "../types";
import { ChoiceTable, FormActions } from "./form";

const SCALE: [number, string][] = [1, 2, 3, 4, 5, 6, 7].map((value) => [value, String(value)]);

interface Props {
  texts: QuestionnaireTexts;
  ui: UiTexts;
  askManipCheck: boolean;
  onSubmit: SubmitAnswers;
}

export default function QuestionnaireStep({ texts, ui, askManipCheck, onSubmit }: Props) {
  const [answers, setAnswers] = useState<Partial<Record<string, number>>>({});
  const [showMissing, setShowMissing] = useState(false);
  const [busy, setBusy] = useState(false);

  const itemRows: [string, string][] = texts.items.map((item) => [item.id, item.text]);
  const manip = texts.manip_check;
  const allKeys = [...itemRows.map(([key]) => key), ...(askManipCheck ? ["manip_check"] : [])];
  const missingKeys = allKeys.filter((key) => answers[key] === undefined);
  const highlighted = showMissing ? missingKeys : [];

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

  return (
    <section className="card form">
      <h1>{texts.title}</h1>
      <p>{texts.intro}</p>

      <p className="scale-legend">
        1 = {texts.scale_min_label}, 7 = {texts.scale_max_label}
      </p>
      <ChoiceTable rows={itemRows} options={SCALE} answers={answers} onChange={setAnswer} missingKeys={highlighted} />

      {askManipCheck && (
        <>
          <p className="scale-legend">
            1 = {manip.scale_min_label}, 7 = {manip.scale_max_label}
          </p>
          <ChoiceTable
            rows={[["manip_check", manip.question]]}
            options={SCALE}
            answers={answers}
            onChange={setAnswer}
            missingKeys={highlighted}
          />
        </>
      )}

      <FormActions
        buttonLabel={ui.continue_button}
        busy={busy}
        warning={showMissing && missingKeys.length > 0 ? ui.answer_all : null}
        onClick={submit}
      />
    </section>
  );
}
