// "How this session works" (SPEC §3.2): one page after "About you" that explains the whole session, and the same
// text in a dialog that the "?" button in the header opens again later. It is the same for every participant and
// never describes how the three tutors differ: each part's own introduction does that.

import { useEffect, useRef, useState } from "react";
import type { EventLogger } from "../events";
import type { GuideTexts } from "../types";
import { FormActions } from "./form";
import { BoldText } from "./RichText";

/** The guide's content: intro, the steps of each part, then the other points. */
function GuideContent({ texts, headingId }: { texts: GuideTexts; headingId: string }) {
  return (
    <>
      <h1 id={headingId}>{texts.title}</h1>
      <p className="lead">{texts.intro}</p>
      <h2 className="guide-subtitle">{texts.parts_title}</h2>
      <ol className="guide-parts">
        {texts.parts.map((part, i) => (
          <li key={i}>
            <BoldText text={part} />
          </li>
        ))}
      </ol>
      {texts.paragraphs.map((paragraph, i) => (
        <p key={i}>
          <BoldText text={paragraph} />
        </p>
      ))}
    </>
  );
}

interface StepProps {
  texts: GuideTexts;
  onContinue: () => Promise<void>;
}

export default function GuideStep({ texts, onContinue }: StepProps) {
  const [busy, setBusy] = useState(false);
  return (
    <section className="card narrow guide" aria-labelledby="guide-title">
      <GuideContent texts={texts} headingId="guide-title" />
      <p className="guide-next">{texts.next}</p>
      <FormActions
        buttonLabel={texts.button}
        busy={busy}
        warning={null}
        onClick={() => {
          setBusy(true);
          void onContinue();
        }}
      />
    </section>
  );
}

interface HelpProps {
  texts: GuideTexts;
  logger: EventLogger;
  stepIndex: number;
}

/** The "?" button in the header and its dialog. Timers keep running while it is open; opening and closing are
 *  logged (guide_opened / guide_closed) so the analysis can see who looked at the guide again. */
export function GuideHelpButton({ texts, logger, stepIndex }: HelpProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    // "close" fires for the Close button and for Escape.
    const onClose = () => logger.log("guide_closed", stepIndex);
    dialog.addEventListener("close", onClose);
    return () => dialog.removeEventListener("close", onClose);
  }, [logger, stepIndex]);

  return (
    <>
      <button
        type="button"
        className="guide-help-button"
        aria-label={texts.help_button}
        title={texts.help_button}
        aria-haspopup="dialog"
        onClick={() => {
          dialogRef.current?.showModal();
          logger.log("guide_opened", stepIndex);
        }}
      >
        ?
      </button>
      <dialog ref={dialogRef} className="guide-dialog" aria-labelledby="guide-dialog-title">
        <GuideContent texts={texts} headingId="guide-dialog-title" />
        <form method="dialog" className="form-actions">
          <button type="submit" className="primary" autoFocus>
            {texts.close_button}
          </button>
        </form>
      </dialog>
    </>
  );
}
