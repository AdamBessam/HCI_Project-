// A timed problem (tutorial, training, post-test): statement, code with 4 blanks,
// Run (visible example only), Submit, and a countdown that auto-submits at 0.
// No feedback on correctness is ever shown.

import { useCallback, useEffect, useRef, useState } from "react";
import { runCode } from "../api";
import type { EventLogger } from "../events";
import type { HintLock, RunResult, SessionState, TutorTexts, UiTexts } from "../types";
import ChatPanel from "./ChatPanel";
import CodeWithBlanks from "./CodeWithBlanks";
import { Timer, useCountdown } from "./Timer";
import TutorPanel from "./TutorPanel";

const BLANK_LOG_DELAY_MS = 1000; // blank_changed is logged after 1 s without typing (SPEC §10)

interface Props {
  token: string;
  state: SessionState; // this component is re-created for every step (key = step index)
  texts: UiTexts;
  tutorTexts: TutorTexts;
  logger: EventLogger;
  onSubmit: (body: { answers: string[]; reason: "submit" | "timeout" }) => Promise<void>;
}

export default function ProblemStep({ token, state, texts, tutorTexts, logger, onSubmit }: Props) {
  const problem = state.problem!;
  const step = state.step;
  const [answers, setAnswers] = useState<string[]>(state.draft_answers ?? ["", "", "", ""]);
  const [runResult, setRunResult] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  // System tutor only: the "try this hint first" lock. Kept here because both a Run and the tutor panel change it.
  const [hintLock, setHintLock] = useState<HintLock | null>(state.tutor?.lock ?? null);

  // Refs hold values that the timer callback needs without re-creating the timer.
  const answersRef = useRef(answers);
  answersRef.current = answers;
  const alreadySubmitted = useRef(false);

  // --- blank_changed logging, debounced per blank ---
  const pendingValues = useRef(new Map<number, string>());
  const pendingTimers = useRef(new Map<number, number>());

  const logBlankNow = useCallback(
    (index: number) => {
      window.clearTimeout(pendingTimers.current.get(index));
      pendingTimers.current.delete(index);
      const value = pendingValues.current.get(index);
      if (value === undefined) return;
      pendingValues.current.delete(index);
      logger.log("blank_changed", step.index, { index, value });
    },
    [logger, step.index],
  );

  const logAllPendingBlanks = useCallback(() => {
    [...pendingValues.current.keys()].forEach(logBlankNow);
  }, [logBlankNow]);

  useEffect(() => {
    logger.log("problem_shown", step.index, { problem_id: problem.id });
    const removeHook = logger.onBeforeLeave(logAllPendingBlanks); // refresh: keep what was just typed
    return () => {
      removeHook();
      logAllPendingBlanks();
    };
  }, [logger, step.index, problem.id, logAllPendingBlanks]);

  function changeAnswer(index: number, value: string) {
    setAnswers((old) => old.map((answer, i) => (i === index ? value : answer)));
    pendingValues.current.set(index, value);
    window.clearTimeout(pendingTimers.current.get(index));
    pendingTimers.current.set(
      index,
      window.setTimeout(() => logBlankNow(index), BLANK_LOG_DELAY_MS),
    );
  }

  // --- submit (button or timer) ---
  const submit = useCallback(
    (reason: "submit" | "timeout") => {
      if (alreadySubmitted.current) return;
      alreadySubmitted.current = true;
      setSubmitting(true);
      logAllPendingBlanks();
      void onSubmit({ answers: answersRef.current, reason });
    },
    [onSubmit, logAllPendingBlanks],
  );

  const remainingMs = useCountdown(state.remaining_ms ?? 0, () => submit("timeout"));

  // --- Run (visible example only) ---
  async function run() {
    if (answers.some((answer) => answer.trim() === "")) {
      setRunResult({ output: "", error: texts.fill_all_blanks });
      return;
    }
    setRunning(true);
    try {
      const result = await runCode(token, step.index, answers);
      setRunResult(result);
      if (result.hint_lock !== undefined) setHintLock(result.hint_lock); // a Run with changed blanks unlocks
    } catch {
      setRunResult({ output: "", error: texts.connection_problem });
    } finally {
      setRunning(false);
    }
  }

  // Training only: the hint panel (system, learner) or the chat (answer_first).
  const tutor = step.type === "training" ? state.tutor : null;
  const chat = step.type === "training" ? state.chat : null;

  return (
    <div className={tutor || chat ? "problem-layout with-tutor" : "problem-layout"}>
      <section className="card">
        <header className="problem-header">
          <div>
            <p className="eyebrow">{texts.problem_headings[step.type]}</p>
            <h1>{problem.title}</h1>
          </div>
          <Timer remainingMs={remainingMs} label={texts.time_left} />
        </header>

        {step.type === "tutorial" && <p className="note">{texts.tutorial_note}</p>}
        <p>{problem.statement}</p>
        <p className="example">
          <span className="muted">{texts.example_label}: </span>
          <code>{problem.example_call}</code> → <code>{problem.example_result}</code>
        </p>

        <CodeWithBlanks skeleton={problem.skeleton} answers={answers} disabled={submitting} onChange={changeAnswer} />

        <div className="actions">
          <button type="button" className="secondary" onClick={run} disabled={submitting || running}>
            {running ? texts.running : texts.run_button}
          </button>
          <button type="button" className="primary" onClick={() => submit("submit")} disabled={submitting}>
            {submitting ? texts.submitting : texts.submit_button}
          </button>
        </div>

        {runResult && (
          <div className="run-output">
            <p className="muted">{texts.run_output_title}</p>
            <pre className={runResult.error ? "error" : ""}>
              {[runResult.output, runResult.error].filter(Boolean).join("\n")}
            </pre>
          </div>
        )}
      </section>

      {tutor && (
        <TutorPanel
          token={token}
          stepIndex={step.index}
          tutor={tutor}
          lock={hintLock}
          onLockChange={setHintLock}
          answers={answers}
          texts={tutorTexts}
          errorText={texts.connection_problem}
          disabled={submitting}
        />
      )}
      {chat && (
        <ChatPanel
          token={token}
          stepIndex={step.index}
          chat={chat}
          texts={tutorTexts}
          getAnswers={() => answersRef.current}
          disabled={submitting}
        />
      )}
    </div>
  );
}
