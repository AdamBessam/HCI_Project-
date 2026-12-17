import { useState } from "react";
import type { GuideTexts, TutorTexts, Version } from "../types";
import { GuideSections } from "./GuideStep";
import { FormActions } from "./form";
import type { Transition } from "./Journey";

const descriptions = {
  answer_first: { action: "Show full solution", sequence: ["Full solution"], result: "Here is the complete set of directions for assembling the model." },
  system: { action: "Show next hint", sequence: ["Small hint", "Hint", "Detailed hint", "Full solution"], result: "Small hint: Start with the base of the model." },
  learner: { action: "Choose a level", sequence: ["Small hint", "Hint", "Detailed hint", "Full solution"], result: "If you choose Small hint: Start with the base of the model." },
};

interface Props {
  version: Version;
  text: string;
  tutorTexts: TutorTexts;
  workspaceInstructions: GuideTexts["sections"];
  transition: Transition;
  onContinue: () => Promise<void>;
}

export default function VersionIntroStep({ version, text, tutorTexts, workspaceInstructions, transition, onContinue }: Props) {
  const [busy, setBusy] = useState(false);
  const preview = descriptions[version];
  const sequence = version === "answer_first" ? preview.sequence : Object.values(tutorTexts.level_labels);

  return (
    <section className="card narrow intro">
      <p className="eyebrow">Before practice</p>
      <h1>Tutor instructions for this part</h1>
      <p className="lead">{text}</p>
      <figure className="illustration tutor-demo">
        <figcaption>{tutorTexts.illustration}</figcaption>
        <div className="mini-panel">
          <p>Illustration using an unrelated activity: assembling a model.</p>
          <dl>
            <div><dt>Control in practice</dt><dd>{preview.action}</dd></div>
            <div>
              <dt>{version === "system" ? "Reveal order" : "Available help"}</dt>
              <dd>{sequence.join(version === "system" ? " → " : " · ")}</dd>
            </div>
            <div><dt>Example response</dt><dd>{preview.result.replace("Small hint", sequence[0])}</dd></div>
          </dl>
        </div>
      </figure>
      <details className="withdrawal-reference">
        <summary>Review workspace instructions</summary>
        <GuideSections sections={workspaceInstructions} />
      </details>
      <FormActions
        buttonLabel={transition.label}
        detail={transition.detail}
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
