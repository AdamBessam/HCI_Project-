import type { HeaderTexts, Step } from "../types";

const PART_PHASES = [
  ["reference_intro", "Lesson"],
  ["pre_test", "First check"],
  ["version_intro", "Tutor"],
  ["training", "Practice"],
  ["prediction", "Estimate"],
  ["post_test", "Final check"],
  ["questionnaire", "Ratings"],
] as const;

export function problemNumber(problemId?: string): number | undefined {
  if (!problemId) return undefined;
  const last = problemId.slice(-1);
  return last === "1" || last === "2" ? Number(last) : undefined;
}

export function phaseLabel(step: Step, texts: HeaderTexts, problemId?: string, visual = false): string {
  const number = problemNumber(problemId);
  if (step.page) return `${texts.steps[step.type]} · ${visual ? "group" : "page"} ${step.page} of 2`;
  return texts.steps[step.type] + (number && step.type === "training" ? ` ${number} of 2` : "");
}

export function PartPhases({ step, lesson = true }: { step: Step; lesson?: boolean }) {
  const phases = lesson ? PART_PHASES : PART_PHASES.slice(1);
  const current = phases.findIndex(([type]) => type === step.type);
  return (
    <ol className="part-phases" aria-label="Phases in this part">
      {phases.map(([type, label], index) => (
        <li key={type} className={index < current ? "past" : undefined} aria-current={index === current ? "step" : undefined}>
          <span className="phase-dot" aria-hidden="true" />
          <span className="phase-label">{label}</span>
        </li>
      ))}
    </ol>
  );
}

export interface Transition {
  label: string;
  detail: string;
}

export function nextStep(step: Step, problemId?: string, mcq = false, interactive = false, visual = false): Transition {
  if (interactive) {
    const transition = interactiveStep(step, problemId, visual);
    if (transition) return transition;
  }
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

/** interactive-mcq-v2 / visual-mcq-v3: the same moments, said plainly. Null falls back to the shared wording. */
function interactiveStep(step: Step, problemId?: string, visual = false): Transition | null {
  const check = step.type === "pre_test" ? "first" : "final";
  const unit = visual ? "group" : "page";
  const Unit = visual ? "Group" : "Page";
  if ((step.type === "pre_test" || step.type === "post_test") && step.page === 1) {
    return { label: `Save ${unit} 1 & continue`, detail: `${Unit} 2 has its own two-minute timer. You can't come back to this ${unit}.` };
  }
  switch (step.type) {
    case "consent": return { label: "I agree and continue", detail: "Next: two quick questions about what you've seen before." };
    case "background": return { label: "See how the session works", detail: "Nothing is timed yet." };
    case "reference_intro": return { label: "Start the first check", detail: `${Unit} 1's two-minute timer starts when you continue.` };
    case "pre_test": return { label: "Save & meet the tutor", detail: "Next is an untimed introduction to the tutor for this part." };
    case "post_test": return { label: "Save & finish this part", detail: `That's the ${check} check done. Next are eight quick ratings about the tutor.` };
    case "version_intro": return { label: "Start practice 1", detail: "Its three-minute timer starts when the exercise opens." };
    case "training": return problemNumber(problemId) === 1
      ? { label: "Save & start practice 2", detail: "The second exercise has its own three-minute timer." }
      : { label: "Save & continue", detail: "Next is an untimed estimate of your score." };
    case "prediction": return { label: "Save & start the final check", detail: `${Unit} 1's two-minute timer starts when you continue.` };
    case "questionnaire":
      return step.block_index === 1
        ? (visual
          ? { label: "Save ratings & take a break", detail: "Next is a suggested two-minute break before Part 2." }
          : { label: "Continue", detail: "Your ratings are saved on the next screen." })
        : { label: "Save & continue", detail: "Next are a few optional choices about both parts." };
    case "break": return { label: "Begin Part 2", detail: "Part 2 starts with an untimed lesson." };
    case "explanations": return { label: "Continue", detail: "Everything on this page is optional." };
    case "debrief": return { label: "Finish the session", detail: "You'll see a confirmation once it's saved." };
    default: return null;
  }
}
