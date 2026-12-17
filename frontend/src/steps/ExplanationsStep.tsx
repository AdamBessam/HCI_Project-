import { useState } from "react";
import type { SubmitAnswers, Texts } from "../types";
import { useFormDraft } from "./drafts";

interface Props {
  token: string;
  stepIndex: number;
  domains: string[];
  prompts: Texts["explanations"];
  onSubmit: SubmitAnswers;
}

export default function ExplanationsStep({ token, stepIndex, domains, prompts, onSubmit }: Props) {
  const [answers, update] = useFormDraft<Record<string, string>>(token, stepIndex, {});
  const [busy, setBusy] = useState(false);

  function question(id: string, text: string) {
    return (
      <p key={id}>
        <label className="question-label" htmlFor={id}>{text}</label>
        <textarea id={id} rows={3} maxLength={2000} value={answers[id] ?? ""}
          onChange={(event) => update((old) => ({ ...old, [id]: event.target.value }))} />
      </p>
    );
  }

  return (
    <section className="card narrow">
      <h1>Optional questions about both parts</h1>
      <p>You can leave any of these questions blank.</p>
      {domains.map((name, index) => (
        <section key={name}>
          <h2>Part {index + 1} · {name}</h2>
          {prompts.per_part.map((item) => question(`part${index + 1}_${item.id}`, item.text))}
        </section>
      ))}
      <h2>Your preference</h2>
      {prompts.overall.map((item) => question(item.id, item.text))}
      <button type="button" className="primary" disabled={busy} onClick={() => {
        setBusy(true);
        void onSubmit(answers);
      }}>Continue to debrief</button>
    </section>
  );
}
