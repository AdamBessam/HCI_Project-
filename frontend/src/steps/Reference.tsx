import { useState } from "react";
import type { EventLogger } from "../events";
import type { TopicReference } from "../types";
import { StatementText } from "./RichText";

interface Props {
  reference: TopicReference;
  logger: EventLogger;
  stepIndex: number;
  expanded?: boolean;
}

export default function Reference({ reference, logger, stepIndex, expanded = false }: Props) {
  function record(open: boolean) {
    logger.log(open ? "reference_opened" : "reference_closed", stepIndex, {});
    void logger.flush();
  }

  return (
    <details className="withdrawal-reference topic-reference" open={expanded}
      onToggle={(event) => record(event.currentTarget.open)}>
      <summary>{reference.title}</summary>
      <div className="reference-content" tabIndex={0} role="region" aria-label={reference.title}>
        {reference.sections.map((section) => (
          <section key={section.title}>
            <h3>{section.title}</h3>
            <StatementText text={section.body} />
          </section>
        ))}
      </div>
    </details>
  );
}

export function ReferenceIntro({ reference, logger, stepIndex, onStart }: Props & { onStart: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  return (
    <section className="card narrow">
      <h1>Read the topic reference</h1>
      <p>Take as much time as you need. You can reopen this sheet during both tests and practice.</p>
      <Reference reference={reference} logger={logger} stepIndex={stepIndex} expanded />
      <p>Start when you are ready. You will have two minutes for the first four questions.</p>
      <button type="button" className="primary" disabled={busy} onClick={() => {
        setBusy(true);
        void onStart();
      }}>Start pre-test</button>
    </section>
  );
}
