// A timed problem (tutorial, pre-test, training, post-test): statement, code with 4 blanks, Run (visible example only) and
// Submit. The countdown is in the header (ParticipantApp); this screen submits when it reaches 0.
// No feedback on correctness is ever shown.
// Layout (SPEC §3.2): training = problem on the left (60%) and the tutor on the right (40%), the same in all
// versions; tutorial, pre-test and post-test = the same problem column, centred, without the tutor.
// Protection (SPEC §4.1, see protection.tsx): no copy or text selection (except in the blanks), no
// paste in the blanks, the content is hidden while the window is not active and for 2 s after PrintScreen, a banner
// asks to return to full screen, and the participant code is watermarked over the problem and the tutor.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { runCode } from "../api";
import type { EventLogger } from "../events";
import { highlight } from "../highlight";
import { Icon, Spinner } from "../icons";
import { copyBlockers, requestFullscreen, useFullscreen, usePrintScreen, Watermark } from "../protection";
import type { ProtectionTexts, RunResult, SessionState, TutorTexts, UiTexts } from "../types";
import type { Transition } from "./Journey";
import CodeWithBlanks from "./CodeWithBlanks";
import QuizQuestions from "./QuizQuestions";
import Reference from "./Reference";
import { StatementText } from "./RichText";
import { Timer } from "./Timer";
import TutorPanel from "./TutorPanel";
import Questions, { AnsweredMarks, SituationScene } from "../learn/Questions";
import SingleQuestion, { type QuestionNavTrigger } from "../learn/SingleQuestion";
import Tutor from "../learn/Tutor";
import { MagnifierProvider, type MagnifierLogEvent } from "../visuals/Magnifier";

const BLANK_LOG_DELAY_MS = 200;

function recoverDraft(key: string, stepIndex: number, serverAnswers: string[]): string[] {
  try {
    const saved = JSON.parse(sessionStorage.getItem(key) ?? "null");
    if (saved?.stepIndex === stepIndex && Array.isArray(saved.answers) && saved.answers.length === serverAnswers.length
        && saved.answers.every((answer: unknown) => typeof answer === "string" && answer.length <= 500)) {
      return saved.answers;
    }
  } catch {
    // When browser storage is unavailable, the server draft still works.
  }
  return serverAnswers;
}

interface Props {
  token: string;
  state: SessionState; // this component is re-created for every step (key = step index)
  remainingMs: number; // the header's countdown: at 0 the answers are submitted
  texts: UiTexts;
  transition: Transition;
  submissionStatus: string | null;
  lastSubmission: string | null;
  tutorTexts: TutorTexts;
  protectionTexts: ProtectionTexts;
  windowActive: boolean; // false while the participant is in another window or tab
  logger: EventLogger;
  onToast: (text: string) => void;
  onSubmit: (body: { answers: string[]; reason: "submit" | "timeout" }) => Promise<void>;
  onExtend: (stepIndex: number) => Promise<void>; // the optional extra minute (practice problems)
  onOpenReference?: () => void;
}

export default function ProblemStep(props: Props) {
  const { token, state, remainingMs, texts, transition, submissionStatus, lastSubmission, tutorTexts, protectionTexts, windowActive, logger, onToast, onSubmit, onExtend, onOpenReference } =
    props;
  const problem = state.problem!;
  const step = state.step;
  const draftKey = `hci-draft:${token}`;
  const navKey = `hci-qidx:${token}:${step.index}`;
  const singleAssess =
    problem.kind === "quiz"
    && state.protocol_version === "visual-mcq-v3"
    && (step.type === "pre_test" || step.type === "post_test");
  const [answers, setAnswers] = useState(() => recoverDraft(draftKey, step.index, state.draft_answers!));
  const initialMount = useRef<{ index: number; restored: boolean } | null>(null);
  if (initialMount.current === null) {
    let index = 0;
    let restored = false;
    if (singleAssess) {
      try {
        const stored = sessionStorage.getItem(navKey);
        const parsed = stored === null ? NaN : Number(stored);
        const count = problem.questions?.length ?? 0;
        if (Number.isInteger(parsed) && parsed >= 0 && parsed < count) {
          index = parsed;
          restored = true;
        }
      } catch {
        // Ignore storage failures.
      }
    }
    initialMount.current = { index, restored };
  }
  const [activeIndex, setActiveIndex] = useState(initialMount.current.index);
  const visitCounts = useRef<Map<number, number>>(new Map([[initialMount.current.index, 1]]));
  const activeIndexRef = useRef(activeIndex);
  activeIndexRef.current = activeIndex;
  const [lastRun, setLastRun] = useState<{ result: RunResult; answers: string[] } | null>(null);
  const [running, setRunning] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [draftStatus, setDraftStatus] = useState(() => answers.some(Boolean) ? "Draft restored" : "");
  const [confirming, setConfirming] = useState(false); // "2 blanks are empty. Submit anyway?"
  const [extending, setExtending] = useState(false);
  const extension = state.extension;
  // The extra-minute offer appears in the last minute of a practice problem (scaled like every timer).
  const offerExtension = !!extension?.available && remainingMs > 0 && remainingMs <= extension.seconds * 1000;
  const submitButton = useRef<HTMLButtonElement>(null);
  const restoreSubmitFocus = useRef(false);

  // Refs hold values that the timer needs without re-creating callbacks.
  const answersRef = useRef(answers);
  answersRef.current = answers;
  const alreadySubmitted = useRef(false);

  // --- Save blank edits to the server as they are typed. ---
  const pendingValues = useRef(new Map<number, string>());
  const pendingTimers = useRef(new Map<number, number>());
  const unconfirmed = useRef(new Map<number, number>());
  const revision = useRef(0);

  const logBlankNow = useCallback(
    (index: number) => {
      window.clearTimeout(pendingTimers.current.get(index));
      pendingTimers.current.delete(index);
      const value = pendingValues.current.get(index);
      if (value === undefined) return;
      pendingValues.current.delete(index);
      const edit = unconfirmed.current.get(index);
      logger.log("blank_changed", step.index, { index, value }, () => {
        if (unconfirmed.current.get(index) !== edit) return;
        unconfirmed.current.delete(index);
        if (!unconfirmed.current.size && !alreadySubmitted.current) setDraftStatus("Draft saved to server");
      });
    },
    [logger, step.index],
  );

  const logAllPendingBlanks = useCallback(() => {
    [...pendingValues.current.keys()].forEach(logBlankNow);
  }, [logBlankNow]);

  useEffect(() => {
    logger.log("problem_shown", step.index, { problem_id: problem.id });
    if (singleAssess) {
      const q = problem.questions?.[activeIndexRef.current];
      const mountTrigger: QuestionNavTrigger = initialMount.current?.restored ? "reload" : "initial";
      try {
        sessionStorage.setItem(navKey, String(activeIndexRef.current));
      } catch {
        // Ignore storage failures.
      }
      if (q?.id) {
        logger.log("question_viewed", step.index, {
          index: activeIndexRef.current,
          question_id: q.id,
          from_index: null,
          trigger: mountTrigger,
          visit: 1,
          answered: Boolean(answersRef.current[activeIndexRef.current]),
        });
      }
    }
    answersRef.current.forEach((value, index) => {
      if (value !== state.draft_answers?.[index]) {
        unconfirmed.current.set(index, ++revision.current);
        pendingValues.current.set(index, value);
      }
    });
    logAllPendingBlanks();
    void logger.flush();
    const removeHook = logger.onBeforeLeave(logAllPendingBlanks); // refresh: keep what was just typed
    return () => {
      removeHook();
      logAllPendingBlanks();
    };
  }, [logger, step.index, problem.id, problem.questions, singleAssess, logAllPendingBlanks, state.draft_answers]);

  function navigateQuestion(nextIndex: number, trigger: QuestionNavTrigger) {
    const questions = problem.questions ?? [];
    setConfirming(false);
    if (nextIndex < 0 || nextIndex >= questions.length) return;
    window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    if (nextIndex === activeIndexRef.current) {
      document.getElementById(`quiz-prompt-${nextIndex}`)?.focus({ preventScroll: true });
      return;
    }
    const prev = activeIndexRef.current;
    activeIndexRef.current = nextIndex;
    setActiveIndex(nextIndex);
    try {
      sessionStorage.setItem(navKey, String(nextIndex));
    } catch {
      // Ignore storage failures.
    }
    const visit = (visitCounts.current.get(nextIndex) ?? 0) + 1;
    visitCounts.current.set(nextIndex, visit);
    const q = questions[nextIndex];
    if (singleAssess && q?.id) {
      logger.log("question_viewed", step.index, {
        index: nextIndex,
        question_id: q.id,
        from_index: prev,
        trigger,
        visit,
        answered: Boolean(answersRef.current[nextIndex]),
      });
      void logger.flush();
    }
  }

  function changeAnswer(index: number, value: string) {
    if (alreadySubmitted.current) return;
    const updated = answersRef.current.map((answer, i) => (i === index ? value : answer));
    answersRef.current = updated;
    setAnswers(updated);
    unconfirmed.current.set(index, ++revision.current);
    try {
      sessionStorage.setItem(draftKey, JSON.stringify({ stepIndex: step.index, answers: updated }));
      setDraftStatus("Saved in this tab · syncing draft");
    } catch {
      setDraftStatus("Saving draft through the server");
    }
    pendingValues.current.set(index, value);
    if (problem.kind === "quiz") {
      logBlankNow(index);
      void logger.flush();
    } else if (!pendingTimers.current.has(index)) {
      pendingTimers.current.set(index, window.setTimeout(() => {
        logAllPendingBlanks();
        void logger.flush();
      }, BLANK_LOG_DELAY_MS));
    }
  }

  // --- submit (button or timer) ---
  const submit = useCallback(
    (reason: "submit" | "timeout") => {
      if (alreadySubmitted.current) return;
      alreadySubmitted.current = true;
      setSubmitting(true);
      setConfirming(false);
      logAllPendingBlanks();
      void logger.flush();
      void onSubmit({ answers: answersRef.current, reason });
    },
    [onSubmit, logAllPendingBlanks],
  );

  // A state reload can return the same step if the client timer fired early.
  useEffect(() => {
    alreadySubmitted.current = false;
    setSubmitting(false);
  }, [state]);

  useEffect(() => {
    if (remainingMs <= 0) submit("timeout");
  }, [remainingMs, submit]);

  const emptyBlanks = answers.filter((answer) => answer.trim() === "").length;
  const quiz = problem.kind === "quiz";

  /** The Submit button: with empty blanks, ask first (error prevention). */
  function askToSubmit() {
    if (emptyBlanks > 0) setConfirming(true);
    else submit("submit");
  }

  useLayoutEffect(() => {
    if (!confirming && restoreSubmitFocus.current) {
      restoreSubmitFocus.current = false;
      if (!submitting) submitButton.current?.focus();
    }
  }, [confirming, submitting]);

  // --- Run (visible example only) ---
  async function run() {
    if (running || submitting) return;
    const runAnswers = answers;
    if (emptyBlanks > 0) {
      setLastRun({ answers: runAnswers, result: { output: "", error: texts.fill_all_blanks } });
      return;
    }
    setRunning(true);
    try {
      const result = await runCode(token, step.index, runAnswers);
      setLastRun({ answers: runAnswers, result });
    } catch {
      setLastRun({ answers: runAnswers, result: { output: "", error: texts.connection_problem } });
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

  const tutor = state.tutor;
  const layout = tutor ? "problem-layout with-tutor" : "problem-layout solo";
  const covers = screenshotHidden ? (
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
  );
  const fullscreenReminder = !fullscreen && (
    <div className="banner fullscreen-banner" role="status">
      <span>{protectionTexts.fullscreen_banner}</span>
      <button type="button" onClick={requestFullscreen}>
        {protectionTexts.fullscreen_button}
      </button>
    </div>
  );

  const logMagnifier = useCallback(
    (evt: MagnifierLogEvent) => {
      if (state.protocol_version !== "visual-mcq-v3") return;
      logger.log("magnifier_used", step.index, {
        trigger: evt.trigger,
        question_index: evt.question_index,
      });
    },
    [logger, state.protocol_version, step.index],
  );

  if (quiz && (state.protocol_version === "interactive-mcq-v2" || state.protocol_version === "visual-mcq-v3")) {
    const assessment = step.type === "pre_test" || step.type === "post_test";
    const heading = texts.problem_headings[step.type];
    const practiceNumber = /train(\d)$/.exec(problem.id)?.[1];
    const questions = problem.questions ?? [];
    const numberOffset = assessment && step.page === 2 ? answers.length : 0;
    const unansweredIndexes = answers.map((a, i) => (a ? -1 : i)).filter((i) => i >= 0);
    const isLastQuestion = activeIndex >= questions.length - 1;
    const allAnswered = unansweredIndexes.length === 0;
    const firstUnanswered = unansweredIndexes[0];
    const groupNumber = step.page ?? 1;
    const kicker = assessment
      ? [heading, step.page ? `Group ${step.page} of 2` : null, `${answers.length} questions`]
      : [heading, practiceNumber ? `Exercise ${practiceNumber} of 2` : null];
    const status = submissionStatus || (submitting ? texts.submitting : draftStatus);
    return (
      <MagnifierProvider onUse={logMagnifier} questionIndex={singleAssess ? activeIndex : null}>
        {fullscreenReminder}
        <div className={`work ${tutor ? "practice" : singleAssess ? "assess single" : "assess"} protected`} {...copyBlockers(logger, step.index)}>
          <section className="work-main problem" data-area="problem">
            <header className="work-head">
              <div>
                <p className="kicker">{kicker.filter(Boolean).map((part) => <span key={part}>{part}</span>)}</p>
                <h1>{problem.title}</h1>
              </div>
              {assessment && (
                <p className="on-your-own">
                  <span>{texts.no_help}</span>
                  {onOpenReference && <button type="button" className="link-button" onClick={onOpenReference}>Open the reference</button>}
                </p>
              )}
            </header>
            {!assessment && (problem.statement || problem.visual) && (
              <div className="exercise-stem">
                {problem.statement && <StatementText text={problem.statement} />}
                {problem.visual && <SituationScene scene={problem.visual} />}
              </div>
            )}
            {singleAssess ? (
              <SingleQuestion
                questions={questions}
                answers={answers}
                activeIndex={activeIndex}
                numberOffset={numberOffset}
                totalInAssessment={questions.length * 2}
                disabled={submitting}
                onChange={changeAnswer}
                onNavigate={navigateQuestion}
              />
            ) : (
              <Questions questions={questions} answers={answers} disabled={submitting} onChange={changeAnswer}
                numberOffset={numberOffset} />
            )}
            <footer className={`work-foot${singleAssess ? " sq-foot" : ""}`}>
              {singleAssess ? (
                <>
                  <div className="sq-foot-left">
                    <button
                      type="button"
                      className="secondary"
                      disabled={activeIndex === 0 || submitting}
                      onClick={() => navigateQuestion(activeIndex - 1, "prev")}
                    >
                      ← Previous
                    </button>
                    <span className="work-status" role="status">{status}</span>
                  </div>
                  {confirming ? (
                    <div className="confirm" role="alertdialog" aria-labelledby="confirm-text">
                      <p id="confirm-text" className="confirm-text">
                        {emptyBlanks === 1 ? texts.quiz_confirm_one : texts.quiz_confirm_many.replace("{n}", String(emptyBlanks))}
                      </p>
                      {unansweredIndexes.length > 0 && (
                        <div className="sq-review-jumps">
                          {unansweredIndexes.map((idx) => (
                            <button
                              key={idx}
                              type="button"
                              className="secondary sq-jump-btn"
                              onClick={() => navigateQuestion(idx, "review")}
                            >
                              Review Q{numberOffset + idx + 1}
                            </button>
                          ))}
                        </div>
                      )}
                      <div className="confirm-buttons">
                        <button type="button" className="secondary" autoFocus onClick={() => {
                          restoreSubmitFocus.current = true;
                          setConfirming(false);
                        }}>
                          {texts.confirm_cancel}
                        </button>
                        <button type="button" className="primary" onClick={() => submit("submit")}>{transition.label}</button>
                      </div>
                    </div>
                  ) : !isLastQuestion ? (
                    <div className="sq-foot-actions">
                      <button
                        ref={submitButton}
                        type="button"
                        className={`secondary${allAnswered ? " sq-ready-submit" : " sq-early-submit"}`}
                        disabled={submitting}
                        aria-busy={submitting}
                        onClick={askToSubmit}
                      >
                        {submitting && <Spinner />}
                        {allAnswered ? transition.label : `Finish group ${groupNumber} early`}
                      </button>
                      <button
                        type="button"
                        className="primary"
                        disabled={submitting}
                        onClick={() => navigateQuestion(activeIndex + 1, "next")}
                      >
                        Next question →
                      </button>
                    </div>
                  ) : allAnswered ? (
                    <div className="sq-foot-actions">
                      <button
                        ref={submitButton}
                        type="button"
                        className="primary"
                        onClick={askToSubmit}
                        disabled={submitting}
                        aria-busy={submitting}
                        aria-describedby="problem-next"
                      >
                        {submitting && <Spinner />}
                        {submitting ? texts.submitting : transition.label}
                      </button>
                    </div>
                  ) : (
                    <div className="sq-foot-actions">
                      <button
                        ref={submitButton}
                        type="button"
                        className="secondary sq-early-submit"
                        disabled={submitting}
                        aria-busy={submitting}
                        onClick={askToSubmit}
                      >
                        Submit group anyway
                      </button>
                      <button
                        type="button"
                        className="primary"
                        disabled={submitting}
                        onClick={() => navigateQuestion(firstUnanswered, "review")}
                      >
                        Review question {numberOffset + firstUnanswered + 1} →
                      </button>
                    </div>
                  )}
                  {(isLastQuestion || allAnswered) && !confirming && (
                    <p id="problem-next" className="transition-detail">
                      {allAnswered ? transition.detail : `${emptyBlanks} ${emptyBlanks === 1 ? "question is" : "questions are"} still unanswered in this group.`}
                    </p>
                  )}
                </>
              ) : (
                <>
                  <AnsweredMarks answers={answers} />
                  <span className="work-status" role="status">{status}</span>
                  {offerExtension && (
                    <span className="extension-offer">
                      <span>{texts.extension_note}</span>
                      <button type="button" className="secondary" disabled={extending || submitting} aria-busy={extending}
                        onClick={() => {
                          setExtending(true);
                          void onExtend(step.index).finally(() => setExtending(false));
                        }}>
                        {extending && <Spinner />}
                        {texts.extension_button}
                      </button>
                    </span>
                  )}
                  {confirming ? (
                    <div className="confirm" role="alertdialog" aria-labelledby="confirm-text">
                      <p id="confirm-text" className="confirm-text">
                        {emptyBlanks === 1 ? texts.quiz_confirm_one : texts.quiz_confirm_many.replace("{n}", String(emptyBlanks))}
                      </p>
                      <div className="confirm-buttons">
                        <button type="button" className="secondary" autoFocus onClick={() => {
                          restoreSubmitFocus.current = true;
                          setConfirming(false);
                        }}>
                          {texts.confirm_cancel}
                        </button>
                        <button type="button" className="primary" onClick={() => submit("submit")}>{transition.label}</button>
                      </div>
                    </div>
                  ) : (
                    <button ref={submitButton} type="button" className="primary" onClick={askToSubmit} disabled={submitting}
                      aria-busy={submitting} aria-describedby="problem-next">
                      {submitting && <Spinner />}
                      {submitting ? texts.submitting : transition.label}
                    </button>
                  )}
                  <p id="problem-next" className="transition-detail">{transition.detail}</p>
                </>
              )}
            </footer>
          </section>
          {tutor && (
            <Tutor token={token} stepIndex={step.index} tutor={tutor} answers={answers} exerciseScene={problem.visual}
              onRevisit={(level) => {
                logger.log("hint_revisited", step.index, { level });
                void logger.flush();
              }}
              texts={tutorTexts} errorText={texts.connection_problem} disabled={submitting} />
          )}
          <Watermark code={state.participant_code} />
        </div>
        {covers}
      </MagnifierProvider>
    );
  }

  return (
    <>
      {fullscreenReminder}
      <div className={`${layout} protected`} {...copyBlockers(logger, step.index)}>
        <section className="card problem" data-area="problem">
          <header className="problem-title">
            <div>
              <p className="eyebrow">{texts.problem_headings[step.type]}</p>
              <h1>{problem.title}</h1>
            </div>
            {(step.type === "pre_test" || step.type === "post_test") && (
              <p className="no-help">
                <Icon name="info" /> {texts.no_help}
              </p>
            )}
          </header>

          {state.reference && <Reference reference={state.reference} logger={logger} stepIndex={step.index} />}
          {!quiz && problem.statement && <StatementText text={problem.statement} />}
          {quiz ? (
            <>
              <div className="editor-label">
                <h2>{texts.quiz_heading}</h2>
                <span>{answers.length - emptyBlanks} of {answers.length} answered · Scroll for all questions</span>
              </div>
              <div className="question-scroll" tabIndex={0} role="region" aria-label="Exercise questions">
                {problem.statement && <StatementText text={problem.statement} />}
                <QuizQuestions questions={problem.questions ?? []} answers={answers} disabled={submitting} onChange={changeAnswer} />
              </div>
            </>
          ) : (
            <>
              <p className="example">
                <span className="example-label">{texts.example_label}</span>
                <code>{highlight(problem.example_call)}</code> <span aria-hidden="true">→</span> <code>{highlight(problem.example_result)}</code>
              </p>
              {problem.example_note && <p className="example-note">Why: {problem.example_note}</p>}

              <div className="editor-label">
                <h2>Python workspace</h2>
                <span>Four editable blanks · Tab to move</span>
              </div>
              <CodeWithBlanks
                skeleton={problem.skeleton}
                answers={answers}
                disabled={submitting}
                placeholder={texts.blank_placeholder}
                onChange={changeAnswer}
                onRun={() => void run()}
                onPasteBlocked={pasteBlocked}
              />
            </>
          )}

          <div className="work-controls">
            {!quiz && <RunOutput result={lastRun?.result} outdated={!!lastRun && lastRun.answers !== answers}
              running={running} texts={texts} />}
            {offerExtension && (
              <div className="extension-offer">
                <span>{texts.extension_note}</span>
                <button type="button" className="secondary" disabled={extending || submitting} aria-busy={extending}
                  onClick={() => {
                    setExtending(true);
                    void onExtend(step.index).finally(() => setExtending(false));
                  }}>
                  {extending && <Spinner />}
                  {texts.extension_button}
                </button>
              </div>
            )}
            {extension?.used && <p className="extension-used">{texts.extension_used}</p>}
            <div className="work-status" role="status">
              {submissionStatus || (submitting ? "Submitting answers…" : draftStatus || lastSubmission)}
            </div>
            {confirming ? (
              <div className="confirm" role="alertdialog" aria-labelledby="confirm-text">
                <p id="confirm-text" className="confirm-text">
                  <Icon name="alert" />
                  {quiz
                    ? (emptyBlanks === 1 ? texts.quiz_confirm_one : texts.quiz_confirm_many.replace("{n}", String(emptyBlanks)))
                    : (emptyBlanks === 1 ? texts.confirm_one : texts.confirm_many.replace("{n}", String(emptyBlanks)))}
                </p>
                <div className="confirm-buttons">
                  <button type="button" className="secondary" autoFocus onClick={() => {
                    restoreSubmitFocus.current = true;
                    setConfirming(false);
                  }}>
                    {texts.confirm_cancel}
                  </button>
                  <button type="button" className="primary" onClick={() => submit("submit")}>
                    {transition.label}
                  </button>
                </div>
              </div>
            ) : (
              <div className="actions">
                {!quiz && <span className="shortcut-hint">{texts.run_shortcut}</span>}
                {!quiz && <button
                  type="button"
                  className="secondary"
                  onClick={() => void run()}
                  disabled={submitting || running}
                  aria-busy={running}
                  aria-keyshortcuts="Control+Enter"
                >
                  {running && <Spinner />}
                  {running ? texts.running : texts.run_button}
                </button>}
                <button ref={submitButton} type="button" className="primary" onClick={askToSubmit} disabled={submitting}
                  aria-busy={submitting} aria-describedby="problem-next">
                  {submitting && <Spinner />}
                  {submitting ? texts.submitting : transition.label}
                </button>
              </div>
            )}

            <p id="problem-next" className="transition-detail">{transition.detail}</p>
          </div>
        </section>

        {tutor && (
          <TutorPanel
            token={token}
            stepIndex={step.index}
            tutor={tutor}
            answers={answers}
            quiz={quiz}
            onRevisit={(level) => {
              logger.log("hint_revisited", step.index, { level });
              void logger.flush();
            }}
            texts={tutorTexts}
            errorText={texts.connection_problem}
            disabled={submitting}
          />
        )}
        <Watermark code={state.participant_code} />
      </div>

      {covers}
    </>
  );
}

/**
 * What Run printed on the visible example. Output and errors look different (icon, colour AND label), and it never
 * says whether the answer is correct.
 */
function RunOutput({ result, outdated, running, texts }: {
  result: RunResult | undefined;
  outdated: boolean;
  running: boolean;
  texts: UiTexts;
}) {
  return (
    <div className="run-output" aria-live="polite">
      {running && <p className="result-placeholder">Running the public example…</p>}
      {!running && !result && <p className="result-placeholder"><strong>Example output</strong> · Run to check this input. Scoring uses separate checks.</p>}
      {!running && outdated && <p className="result-placeholder">
        <strong>Outdated result</strong> · Code changed since this result. Select Run to check your current code.
      </p>}
      {!running && result && (result.output || !result.error) && (
        <div className="output-block">
          <p className="output-label">
            <Icon name="output" /> {texts.run_output_title}
          </p>
          <pre>{result.output}</pre>
        </div>
      )}
      {!running && result?.error && (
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
