import { useLayoutEffect, useRef, useState } from "react";
import type { GuideTexts } from "../types";
import { FormActions } from "./form";

interface Props {
  texts: GuideTexts;
  onContinue: () => void;
  onBack: () => void;
}

export function GuideSections({ sections }: { sections: GuideTexts["sections"] }) {
  return (
    <div className="reading-sections">
      {sections.map((section) => (
        <section key={section.heading}>
          <h2>{section.heading}</h2>
          {section.paragraphs?.map((paragraph) => <p key={paragraph}>{paragraph}</p>)}
          {section.steps && <ol className="guide-steps">{section.steps.map((step) => <li key={step}>{step}</li>)}</ol>}
          {section.items && <ul className="guide-items">{section.items.map((item) => <li key={item}>{item}</li>)}</ul>}
        </section>
      ))}
    </div>
  );
}

export default function GuideStep({ texts, onContinue, onBack }: Props) {
  const [busy, setBusy] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  useLayoutEffect(() => {
    window.scrollTo(0, 0);
    heading.current?.focus({ preventScroll: true });
  }, []);

  return (
    <section className="card narrow guide">
      <p className="eyebrow">Session guide · before the tutorial</p>
      <h1 tabIndex={-1} ref={heading}>{texts.title}</h1>
      <p className="lead">{texts.intro}</p>
      <GuideSections sections={texts.sections} />
      <div className="consent-actions">
        <button type="button" className="secondary" disabled={busy} onClick={onBack}>Back to background</button>
        <FormActions
          buttonLabel={texts.button}
          busy={busy}
          detail={texts.next}
          warning={null}
          onClick={() => {
            setBusy(true);
            onContinue();
          }}
        />
      </div>
    </section>
  );
}
