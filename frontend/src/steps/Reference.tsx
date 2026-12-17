import type { TopicReference } from "../types";
import { StatementText } from "./RichText";

export default function Reference({ reference }: { reference: TopicReference }) {
  return (
    <details className="withdrawal-reference topic-reference">
      <summary>{reference.title}</summary>
      {reference.sections.map((section) => (
        <section key={section.title}>
          <h3>{section.title}</h3>
          <StatementText text={section.body} />
        </section>
      ))}
    </details>
  );
}
