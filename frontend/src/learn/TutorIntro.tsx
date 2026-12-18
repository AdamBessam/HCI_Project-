// interactive-mcq-v2 version_intro: meet the tutor before practice. The same page in both conditions except the
// policy sentence and the lock state of the preview cards (the preview is the real panel, not clickable).

import { useState } from "react";
import { Spinner } from "../icons";
import type { TutorTexts } from "../types";
import type { Transition } from "../steps/Journey";
import { TutorPreview } from "./Tutor";

interface Props {
  mode: "system" | "learner";
  part: number;
  policy: string;
  texts: TutorTexts;
  transition: Transition;
  onContinue: () => Promise<void>;
}

export default function TutorIntro({ mode, part, policy, texts, transition, onContinue }: Props) {
  const [busy, setBusy] = useState(false);
  return (
    <section className="tutor-intro">
      <div className="tutor-intro-copy">
        <p className="kicker"><span>Part {part}</span><span>Meet the tutor</span><span>Untimed</span></p>
        <h1>Your tutor for this part</h1>
        <p className="lede">{policy}</p>
        <ul className="facts">
          <li><strong>What each level gives.</strong> Level 1 points you to where to look. Level 2 shows the steps without the answer.
            Level 3 works through a similar example. Level 4 shows the full solution for the exercise.</li>
          <li><strong>Your answers stay yours.</strong> You can change them while hints are open, until you save the exercise.</li>
          <li><strong>Opened hints stay.</strong> Select an opened level to read it again.</li>
          <li><strong>It's up to you.</strong> Use the tutor as much or as little as you like. There's no waiting between levels.</li>
        </ul>
        <p className="practice-note">Next: two practice exercises, three minutes each. The tutor sits on the right of each one.</p>
        <div className="page-actions start">
          <button type="button" className="primary large" disabled={busy} aria-busy={busy} aria-describedby="tutor-intro-next"
            onClick={() => {
              setBusy(true);
              void onContinue();
            }}>
            {busy && <Spinner />}{transition.label}
          </button>
          <p id="tutor-intro-next" className="transition-detail">{transition.detail}</p>
        </div>
      </div>
      <figure className="tutor-intro-preview">
        <figcaption>What the tutor will look like · preview</figcaption>
        <TutorPreview texts={texts} mode={mode} />
      </figure>
    </section>
  );
}
