// "How this session works": an overview shown once, after the background questions and before the practice problem.
// It is part of the background step (no step of its own), so the session plan and the data do not change.

import { useState } from "react";
import type { GuideTexts } from "../types";
import { FormActions } from "./form";

interface Props {
  texts: GuideTexts;
  onContinue: () => void;
}

export default function GuideStep({ texts, onContinue }: Props) {
  const [busy, setBusy] = useState(false);

  return (
    <section className="card narrow guide">
      <h1>{texts.title}</h1>
      <p className="lead">{texts.intro}</p>

      {texts.sections.map((section, i) => (
        <div key={i} className="guide-section">
          <h2>{section.heading}</h2>
          {section.paragraphs?.map((paragraph, j) => <p key={j}>{paragraph}</p>)}
          {section.steps && (
            <ol className="guide-steps">
              {section.steps.map((step, j) => <li key={j}>{step}</li>)}
            </ol>
          )}
          {section.items && (
            <ul className="guide-items">
              {section.items.map((item, j) => <li key={j}>{item}</li>)}
            </ul>
          )}
        </div>
      ))}

      <p className="guide-next">{texts.next}</p>
      <FormActions
        buttonLabel={texts.button}
        busy={busy}
        warning={null}
        onClick={() => {
          setBusy(true);
          onContinue();
        }}
      />
    </section>
  );
}
