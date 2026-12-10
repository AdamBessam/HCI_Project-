// A timed problem (tutorial, training, post-test): statement, code with 4 blanks, Run (visible example only) and
// Submit. The countdown is in the header (ParticipantApp); this screen submits when it reaches 0.
// No feedback on correctness is ever shown.
// Layout (SPEC §3.2): training = problem on the left (60%) and the AI Tutor on the right (40%), the same in all
// versions; tutorial and post-test = the same problem column, centred, without the tutor.
// Protection (SPEC §4.1, see protection.tsx): no copy or text selection (except in the blanks and the chat box), no
// paste in the blanks, the content is hidden while the window is not active and for 2 s after PrintScreen, a banner
// asks to return to full screen, and the participant code is watermarked over the problem and the tutor.

import { useCallback, useEffect, useRef, useState } from "react";
import { runCode } from "../api";
import type { EventLogger } from "../events";
import { highlight } from "../highlight";
import { Icon, Spinner } from "../icons";
import { copyBlockers, requestFullscreen, useFullscreen, usePrintScreen, Watermark } from "../protection";
import type { HintLock, ProtectionTexts, RunResult, SessionState, TutorTexts, UiTexts } from "../types";
import ChatPanel from "./ChatPanel";
import CodeWithBlanks from "./CodeWithBlanks";
import { Timer } from "./Timer";
import TutorPanel from "./TutorPanel";

const BLANK_LOG_DELAY_MS = 1000; // blank_changed is logged after 1 s without typing (SPEC §10)

interface Props {
  token: string;
  state: SessionState; // this component is re-created for every step (key = step index)
  remainingMs: number; // the header's countdown: at 0 the answers are submitted
  texts: UiTexts;
  tutorTexts: TutorTexts;
  protectionTexts: ProtectionTexts;
  windowActive: boolean; // false while the participant is in another window or tab
  logger: EventLogger;
  onToast: (text: string) => void;
  onSubmit: (body: { answers: string[]; reason: "submit" | "timeout" }) => Promise<void>;
}

export default function ProblemStep(props: Props) {
  const { token, state, remainingMs, texts, tutorTexts, protectionTexts, windowActive, logger, onToast, onSubmit } =
    props;
  const problem = state.problem!;
  const step = state.step;
  const [answers, setAnswers] = useState<string[]>(state.draft_answers ?? ["", "", "", ""]);
  const [runResult, setRunResult] = useState<RunResult | null>(null);
  const [running, setRunning] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [confirming, setConfirming] = useState(false); // "2 blanks are empty. Submit anyway?"
  // System tutor only: the "try this hint first" lock. Kept here because both a Run and the tutor panel change it.
  const [hintLock, setHintLock] = useState<HintLock | null>(state.tutor?.lock ?? null);

  // Refs hold values that the timer needs without re-creating callbacks.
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
      setConfirming(false);
      logAllPendingBlanks();
      void onSubmit({ answers: answersRef.current, reason });
    },
    [onSubmit, logAllPendingBlanks],
  );

  useEffect(() => {
    if (remainingMs <= 0) submit("timeout");
  }, [remainingMs, submit]);

  const emptyBlanks = answers.filter((answer) => answer.trim() === "").length;

  /** The Submit button: with empty blanks, ask first (error prevention). */
  function askToSubmit() {
    if (emptyBlanks > 0) setConfirming(true);
    else submit("submit");
  }

  // --- Run (visible example only) ---
  async function run() {
    if (running || submitting) return;
    if (emptyBlanks > 0) {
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

  // --- protection (SPEC §4.1) ---
  // Leaving the window hides the content until the participant comes back AND clicks (the timer keeps running).
  const [hiddenSinceLeaving, setHiddenSinceLeaving] = useState(!windowActive);
  useEffect(() => {
    if (!windowActive) setHiddenSinceLeaving(true);
  }, [windowActive]);
  const screenshotHidden = usePrintScreen(logger, step.index);
  const fullscreen = useFullscreen(logger, step.index);

  function pasteBlocked(index: number, action: "paste" | "drop") {
    logger.log("paste_blocked", step.index, { index, action });
    onToast(protectionTexts.paste_blocked);
  }

  // Training only: the hint panel (system, learner) or the chat (answer_first).
  const tutor = step.type === "training" ? state.tutor : null;
  const chat = step.type === "training" ? state.chat : null;
  const layout = tutor || chat ? "problem-layout with-tutor" : "problem-layout solo";

  return (
    <>
      {!fullscreen && (
        <div className="banner fullscreen-banner" role="status">
          <span>{protectionTexts.fullscreen_banner}</span>
          <button type="button" onClick={requestFullscreen}>
            {protectionTexts.fullscreen_button}
          </button>
        </div>
      )}
      <div className={`${layout} protected`} {...copyBlockers(logger, step.index)}>
        <section className="card problem" data-area="problem">
          <header className="problem-title">
            <div>
              <p className="eyebrow">{texts.problem_headings[step.type]}</p>
              <h1>{problem.title}</h1>
            </div>
            {step.type === "post_test" && (
              <p className="no-help">
                <Icon name="info" /> {texts.no_help}
              </p>
            )}
          </header>

          {step.type === "tutorial" && <p className="note">{texts.tutorial_note}</p>}
          <p className="statement">{problem.statement}</p>
          <p className="example">
            <span className="example-label">{texts.example_label}</span>
            <code>{highlight(problem.example_call)}</code> <span aria-hidden="true">→</span> <code>{highlight(problem.example_result)}</code>
          </p>

          <CodeWithBlanks
            skeleton={problem.skeleton}
            answers={answers}
            disabled={submitting}
            placeholder={texts.blank_placeholder}
            onChange={changeAnswer}
            onRun={() => void run()}
            onPasteBlocked={pasteBlocked}
          />

          {confirming ? (
            <div className="confirm" role="alertdialog" aria-labelledby="confirm-text">
              <p id="confirm-text" className="confirm-text">
                <Icon name="alert" />
                {emptyBlanks === 1 ? texts.confirm_one : texts.confirm_many.replace("{n}", String(emptyBlanks))}
              </p>
              <div className="confirm-buttons">
                <button type="button" className="secondary" autoFocus onClick={() => setConfirming(false)}>
                  {texts.confirm_cancel}
                </button>
                <button type="button" className="primary" onClick={() => submit("submit")}>
                  {texts.confirm_submit}
                </button>
              </div>
            </div>
          ) : (
            <div className="actions">
              <span className="shortcut-hint">{texts.run_shortcut}</span>
              <button
                type="button"
                className="secondary"
                onClick={() => void run()}
                disabled={submitting || running}
                aria-busy={running}
                aria-keyshortcuts="Control+Enter"
              >
                {running && <Spinner />}
                {running ? texts.running : texts.run_button}
              </button>
              <button type="button" className="primary" onClick={askToSubmit} disabled={submitting} aria-busy={submitting}>
                {submitting && <Spinner />}
                {submitting ? texts.submitting : texts.submit_button}
              </button>
            </div>
          )}

          <RunOutput result={runResult} texts={texts} />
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
        <Watermark code={state.participant_code} />
      </div>

      {screenshotHidden ? (
        <div className="cover" role="status">
          <p>{protectionTexts.screenshot}</p>
        </div>
      ) : (
        hiddenSinceLeaving && (
          <div className="cover" onClick={() => setHiddenSinceLeaving(false)}>
            <p>{protectionTexts.window_inactive}</p>
            <Timer remainingMs={remainingMs} texts={texts} announce={false} />
            <button type="button" className="primary" autoFocus>
              {texts.continue_button}
            </button>
          </div>
        )
      )}
    </>
  );
}

/**
 * What Run printed on the visible example. Output and errors look different (icon, colour AND label), and it never
 * says whether the answer is correct.
 */
function RunOutput({ result, texts }: { result: RunResult | null; texts: UiTexts }) {
  if (!result) return null;
  return (
    <div className="run-output" aria-live="polite">
      {(result.output || !result.error) && (
        <div className="output-block">
          <p className="output-label">
            <Icon name="output" /> {texts.run_output_title}
          </p>
          <pre>{result.output}</pre>
        </div>
      )}
      {result.error && (
        <div className="output-block error">
          <p className="output-label">
            <Icon name="alert" /> {texts.run_error_title}
          </p>
          <pre>{result.error}</pre>
        </div>
      )}
    </div>
  );
}
