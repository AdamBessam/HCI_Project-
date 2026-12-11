import type { HeaderTexts, Step } from "../types";

const PART_PHASES = [
  ["pre_test", "Pre-test"],
  ["version_intro", "Tutor setup"],
  ["training", "Practice"],
  ["prediction", "Prediction"],
  ["post_test", "Post-test"],
  ["questionnaire", "Questionnaire"],
] as const;

export function problemNumber(problemId?: string): number | undefined {
  if (!problemId) return undefined;
  const last = problemId.slice(-1);
  return last === "1" || last === "2" ? Number(last) : undefined;
}

export function phaseLabel(step: Step, texts: HeaderTexts, problemId?: string): string {
  const number = problemNumber(problemId);
  return texts.steps[step.type] + (number && (step.type === "training" || step.type === "post_test") ? ` ${number} of 2` : "");
}

export function PartPhases({ step }: { step: Step }) {
  const current = PART_PHASES.findIndex(([type]) => type === step.type);
  return (
    <ol className="part-phases" aria-label="Phases in this part">
      {PART_PHASES.map(([type, label], index) => (
        <li key={type} className={index < current ? "past" : undefined} aria-current={index === current ? "step" : undefined}>
          {label}
        </li>
      ))}
    </ol>
  );
}

export interface Transition {
  label: string;
  detail: string;
}

export function nextStep(step: Step, problemId?: string): Transition {
  switch (step.type) {
    case "consent": return { label: "I agree and continue", detail: "Next is an untimed questionnaire about your programming background." };
    case "background": return { label: "Review session guide", detail: "You’ll review the instructions before the tutorial timer starts." };
    case "tutorial": return { label: "Submit & start Part 1 pre-test", detail: "The pre-test timer starts when this submission is saved." };
    case "pre_test": return { label: "Submit & review tutor instructions", detail: "Next is an untimed introduction to the tutor controls for this part." };
    case "version_intro": return { label: "Start timed practice 1", detail: "The timer starts as soon as the first practice problem opens." };
    case "training": return problemNumber(problemId) === 1
      ? { label: "Submit & start practice 2", detail: "The second practice timer starts when this submission is saved." }
      : { label: "Submit & go to prediction", detail: "Next is an untimed prediction for the post-test." };
    case "prediction": return { label: "Save prediction & start post-test 1", detail: "The first post-test timer starts when your prediction is saved." };
    case "post_test": return problemNumber(problemId) === 1
      ? { label: "Submit & start post-test 2", detail: "The second post-test timer starts when this submission is saved." }
      : { label: "Submit & open questionnaire", detail: "Next is an untimed questionnaire about the tutor." };
    case "questionnaire":
      if (step.block_index === 1) return { label: "Save & start Part 2 pre-test", detail: "The next pre-test timer starts when your ratings are saved." };
      if (step.block_index === 2) return { label: "Save & take a break", detail: "Next is a short break. You choose when to resume." };
      return { label: "Save & open debrief", detail: "Next is an untimed debrief and optional comment." };
    case "break": return { label: "Start Part 3 pre-test", detail: "This opens the final part and starts its pre-test timer immediately." };
    case "debrief": return { label: "Save & finish session", detail: "You’ll see a confirmation once the session is saved." };
    case "done": return { label: "", detail: "" };
  }
}
