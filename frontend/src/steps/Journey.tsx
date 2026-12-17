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
  if (step.page) return `${texts.steps[step.type]} · page ${step.page} of 2`;
  return texts.steps[step.type] + (number && step.type === "training" ? ` ${number} of 2` : "");
}

export function PartPhases({ step }: { step: Step }) {
  if (step.type === "reference_intro") return null;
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

export function nextStep(step: Step, problemId?: string, mcq = false): Transition {
  if (step.page === 1) {
    return { label: "Submit & start page 2", detail: "The next page has its own timer. This page is saved when you continue." };
  }
  if (mcq && step.type === "questionnaire" && step.block_index === 2) {
    return { label: "Save & continue", detail: "Next are optional questions about both parts." };
  }
  switch (step.type) {
    case "reference_intro": return { label: "Start pre-test", detail: "The two-minute timer for page 1 starts when you continue." };
    case "explanations": return { label: "Continue to debrief", detail: "You can leave any of these questions blank." };
    case "consent": return { label: "I agree and continue", detail: "Next is an untimed questionnaire about your programming background." };
    case "background": return { label: "Review session guide", detail: "You’ll review the instructions before the tutorial timer starts." };
    case "tutorial": return { label: "Submit & start Part 1 pre-test", detail: "The pre-test timer starts when this submission is saved." };
    case "pre_test": return { label: "Submit & review tutor instructions", detail: "Next is an untimed introduction to the tutor controls for this part." };
    case "version_intro": return { label: "Start timed practice 1", detail: "The timer starts as soon as the first practice problem opens." };
    case "training": return problemNumber(problemId) === 1
      ? { label: "Submit & start practice 2", detail: "The second practice timer starts when this submission is saved." }
      : { label: "Submit & go to prediction", detail: "Next is an untimed prediction for the post-test." };
    case "prediction": return { label: "Save prediction & start post-test", detail: "The post-test timer starts when your prediction is saved." };
    case "post_test": return { label: "Submit & open questionnaire", detail: "Well done. Next is an untimed questionnaire about the tutor." };
    case "questionnaire":
      if (step.block_index === 1) return { label: "Continue", detail: "Next is a short pause. Your ratings are saved when you begin Part 2." };
      if (step.block_index === 2) return { label: "Save & take a break", detail: "Next is a short break. You choose when to resume." };
      return { label: "Save & open debrief", detail: "Next is an untimed debrief and optional comment." };
    case "break": return { label: "Start Part 3", detail: "This opens the final part and starts its pre-test timer immediately." };
    case "debrief": return { label: "Save & finish session", detail: "You’ll see a confirmation once the session is saved." };
    case "done": return { label: "", detail: "" };
  }
}
