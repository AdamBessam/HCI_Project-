// The participant's session. Asks the server "what is my current step?" and renders it by type, under the header
// (part, step, timer, progress) that every screen shares (SPEC §3.2).
// The server decides everything (order, timers); this component never goes back a step.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { HttpError, extendTime, getState, getTexts, submitStep, withRetry, type SubmitBody } from "./api";
import type { EventLogger } from "./events";
import { useWindowActive } from "./protection";
import BackgroundStep from "./steps/BackgroundStep";
import BreakStep from "./steps/BreakStep";
import CompletionStep from "./steps/CompletionStep";
import ConsentStep from "./steps/ConsentStep";
import { forgetPreviousForm } from "./steps/drafts";
import DebriefStep from "./steps/DebriefStep";
import Header from "./steps/Header";
import PredictionStep from "./steps/PredictionStep";
import ProblemStep from "./steps/ProblemStep";
import Reference, { ReferenceIntro } from "./steps/Reference";
import ExplanationsStep from "./steps/ExplanationsStep";
import QuestionnaireStep from "./steps/QuestionnaireStep";
import { Message } from "./steps/SimpleSteps";
import { useStepCountdown } from "./steps/Timer";
import { nextStep } from "./steps/Journey";
import { useToast } from "./steps/Toast";
import VersionIntroStep from "./steps/VersionIntroStep";
import Lesson from "./learn/Lesson";
import ReferenceDrawer from "./learn/ReferenceDrawer";
import Estimate from "./learn/Estimate";
import TutorIntro from "./learn/TutorIntro";
import Choices from "./learn/Choices";
import { AssetProvider, domainAssetResolver } from "./visuals/assets";
import { MagnifierProvider, type MagnifierLogEvent } from "./visuals/Magnifier";
import type { SessionState, Texts } from "./types";

const FALLBACK_CONNECTION_TEXT = "Connection problem. Retrying...";

function errorMessage(error: unknown): string {
  if (error instanceof HttpError && error.status === 404) {
    return "This session link is not valid. Please call the experimenter.";
  }
  return `Something went wrong. Please call the experimenter. (${String(error)})`;
}

interface Props {
  token: string;
  logger: EventLogger;
}

export default function ParticipantApp({ token, logger }: Props) {
  const [state, setState] = useState<SessionState | null>(null);
  const [texts, setTexts] = useState<Texts | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [lastSubmission, setLastSubmission] = useState<string | null>(null);
  const [submissionStatus, setSubmissionStatus] = useState<string | null>(null);
  const mainRef = useRef<HTMLElement>(null);
  const [fatalError, setFatalError] = useState<string | null>(null);
  const [toast, showToast] = useToast();
  const [referenceOpen, setReferenceOpen] = useState(false);
  const [backgroundView, setBackgroundView] = useState<"background" | "guide" | "information">("background");

  const reloadState = useCallback(() => {
    withRetry(() => getState(token), (error) => {
      setRetrying(true);
      if (error instanceof HttpError && error.status === 503) {
        setSubmissionStatus("Waiting for grading to recover. The app will retry.");
      }
    })
      .then((next) => {
        setRetrying(false);
        setSubmissionStatus(null);
        setState(next);
      })
      .catch((error) => setFatalError(errorMessage(error)));
  }, [token]);

  useEffect(() => {
    withRetry(getTexts, () => setRetrying(true))
      .then(setTexts)
      .catch((error) => setFatalError(errorMessage(error)));
    reloadState();
  }, [reloadState]);

  useEffect(() => {
    // A cached page can contain a task the server already closed in another tab.
    const hide = () => document.documentElement.classList.add("participant-page-hidden");
    const restore = (event: PageTransitionEvent) => {
      if (event.persisted) window.location.reload();
    };
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", restore);
    return () => {
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", restore);
    };
  }, []);

  const stepIndex = state?.step.index;
  useLayoutEffect(() => {
    if (stepIndex === undefined || !texts) return;
    window.scrollTo(0, 0);
    mainRef.current?.focus({ preventScroll: true });
  }, [stepIndex, texts]);
  useEffect(() => setReferenceOpen(false), [stepIndex]);
  useEffect(() => {
    if (stepIndex !== undefined) forgetPreviousForm(token, stepIndex);
    const key = `hci-draft:${token}`;
    try {
      const draft = JSON.parse(sessionStorage.getItem(key) ?? "null");
      if (stepIndex !== undefined && draft?.stepIndex < stepIndex) sessionStorage.removeItem(key);
    } catch {
      // The server draft is still available when browser storage is disabled.
    }
  }, [stepIndex, token]);

  /** Submit the current step and show the next one. If the server says the step is
   *  no longer current (409, e.g. the timer already submitted it), just reload. */
  const submit = useCallback(
    async (body: Omit<SubmitBody, "step_index">) => {
      if (!state) return;
      try {
        const next = await withRetry(
          () => submitStep(token, { step_index: state.step.index, ...body }),
          (error) => setSubmissionStatus(error instanceof HttpError && error.status === 503
            ? "Grading is temporarily unavailable. The app will retry your submission."
            : "Waiting for the server to confirm your submission. The app will retry."),
        );
        setRetrying(false);
        setSubmissionStatus(null);
        setLastSubmission(next.submit_reason && texts
          ? next.submit_reason === "timeout" ? texts.ui.timeout_submitted : texts.ui.submitted
          : null);
        setState(next);
      } catch (error) {
        if (error instanceof HttpError && error.status === 409) reloadState();
        else setFatalError(errorMessage(error));
      }
    },
    [state, texts, token, reloadState],
  );

  // Logs when the participant leaves the window and comes back, on every step (SPEC §4.1). Problem screens hide
  // their content while the window is not active.
  const windowActive = useWindowActive(logger, state?.step.index ?? null);
  // One countdown for the current step: the header shows it, the problem screen submits at 0.
  const remainingMs = useStepCountdown(state?.step.index ?? null, state?.remaining_ms ?? null);

  if (fatalError) return <Message text={fatalError} />;
  if (!state || !texts) {
    return <Message text={submissionStatus || (retrying ? FALLBACK_CONNECTION_TEXT : "Loading study…")} busy />;
  }

  const currentState = state;
  const currentTexts = texts;
  const ui = texts.ui;
  const mcq = state.block_count === 2;
  const visualV3 = state.protocol_version === "visual-mcq-v3";
  const interactive = state.protocol_version === "interactive-mcq-v2" || visualV3;
  const transition = nextStep(state.step, state.problem?.id, mcq, interactive, visualV3);
  // interactive-mcq-v2 and visual-mcq-v3: the reference is a side drawer on every step of a part after the lesson.
  // In visual-mcq-v3, the drawer shows rules only (no lesson steps or replays).
  const drawer = interactive && !!state.reference && state.step.type !== "reference_intro";
  const assetResolver = domainAssetResolver(state.domain);
  const submitAnswers = (data: Record<string, unknown>) => submit({ data });

  /** The optional extra minute on a practice problem: the server moves the deadline and returns the new state. */
  const extend = async (stepIndex: number) => {
    try {
      setState(await extendTime(token, stepIndex));
    } catch {
      showToast(texts?.ui.connection_problem ?? "Connection problem.");
      reloadState();
    }
  };
  const information = {
    mcq,
    interactive,
    texts: currentTexts.consent,
    participantCode: currentState.participant_code,
    sessionKey: currentState.session_key,
    pilot: currentState.is_pilot,
  };

  // One screen per step type. `key` makes React create a fresh screen for every step.
  function renderStep(): JSX.Element {
    const step = currentState.step;
    const key = step.index;
    switch (step.type) {
      case "consent":
        return <ConsentStep key={key} {...information} onSubmit={submitAnswers} />;
      case "background":
        return <BackgroundStep key={key} token={token} stepIndex={key} texts={currentTexts.background}
          information={information} mcq={mcq} guide={currentTexts.guide} ui={ui} onSubmit={submitAnswers}
          onView={interactive ? setBackgroundView : undefined} />;
      case "reference_intro":
        if (interactive && currentState.lesson?.length) {
          const logLessonMag = (evt: MagnifierLogEvent) => {
            if (!visualV3) return;
            logger.log("magnifier_used", key, {
              trigger: evt.trigger,
              question_index: null,
            });
          };
          return (
            <MagnifierProvider onUse={logLessonMag} questionIndex={null}>
              <Lesson key={key} title={currentState.domain_title ?? currentState.reference!.title} domain={currentState.domain}
                part={step.block_index ?? 1} lesson={currentState.lesson} reference={currentState.reference!} stepIndex={key}
                logger={logger} transition={transition} onStart={(lessonMotion) => submitAnswers({ ready: true, lesson_motion: lessonMotion })} />
            </MagnifierProvider>
          );
        }
        return <ReferenceIntro key={key} reference={currentState.reference!} stepIndex={key} logger={logger}
          onStart={() => submitAnswers({ ready: true })} />;
      case "explanations":
        if (interactive && currentState.hint_use) {
          return <Choices key={key} token={token} stepIndex={key} texts={currentTexts.explanations} hintUse={currentState.hint_use}
            transition={transition} onSubmit={submitAnswers} />;
        }
        return <ExplanationsStep key={key} token={token} stepIndex={key} prompts={currentTexts.explanations}
          domains={currentState.domain_titles!} onSubmit={submitAnswers} />;
      case "tutorial":
      case "pre_test":
      case "training":
      case "post_test":
        return (
          <ProblemStep
            key={key}
            token={token}
            state={currentState}
            remainingMs={remainingMs ?? 0}
            transition={transition}
            submissionStatus={submissionStatus}
            lastSubmission={lastSubmission}
            texts={ui}
            tutorTexts={currentTexts.tutor}
            protectionTexts={currentTexts.protection}
            windowActive={windowActive}
            logger={logger}
            onToast={showToast}
            onSubmit={submit}
            onExtend={extend}
            onOpenReference={drawer ? () => setReferenceOpen(true) : undefined}
          />
        );
      case "version_intro":
        if (interactive && (step.version === "system" || step.version === "learner")) {
          return <TutorIntro key={key} mode={step.version} part={step.block_index ?? 1} policy={currentTexts.version_intro[step.version]}
            texts={currentTexts.tutor} transition={transition} onContinue={() => submit({})} />;
        }
        return (
          <VersionIntroStep
            key={key}
            version={step.version!}
            text={currentTexts.version_intro[step.version!]}
            tutorTexts={currentTexts.tutor}
            workspaceInstructions={currentTexts.guide.sections.slice(mcq ? 1 : 2)}
            transition={transition}
            onContinue={() => submit({})}
          />
        );
      case "prediction":
        if (interactive) {
          return <Estimate key={key} token={token} stepIndex={key} texts={currentTexts.prediction} items={currentState.post_items ?? 8}
            part={step.block_index ?? 1} transition={transition} onSubmit={submitAnswers} />;
        }
        return <PredictionStep key={key} token={token} stepIndex={key} texts={currentTexts.prediction}
          transition={transition} onSubmit={submitAnswers} />;
      case "questionnaire":
        return (
          <QuestionnaireStep
            key={key}
            token={token}
            stepIndex={key}
            texts={currentTexts.questionnaire}
            domain={currentState.domain_title}
            ui={ui}
            transition={transition}
            onSubmit={submitAnswers}
            pause={step.block_index === 1 && !visualV3 ? currentTexts.part_transition : undefined}
            direct={interactive}
            part={step.block_index ?? undefined}
          />
        );
      case "break":
        return (
          <BreakStep
            key={key}
            remainingMs={remainingMs ?? 0}
            totalMs={step.time_limit_s ? step.time_limit_s * 1000 : null}
            interactive={interactive}
            texts={currentTexts.break}
            transition={transition}
            onSubmit={submitAnswers}
          />
        );
      case "debrief":
        return <DebriefStep mcq={mcq} key={key} token={token} stepIndex={key} texts={currentTexts.debrief}
          consentTexts={currentTexts.consent} transition={transition} onSubmit={submitAnswers} participantCode={currentState.participant_code}
          sessionKey={currentState.session_key} />;
      case "done":
        return <CompletionStep message={currentTexts.done} participantCode={currentState.participant_code}
          sessionKey={currentState.session_key} />;
    }
  }

  return (
    <AssetProvider value={assetResolver}>
      <div className={`participant${interactive ? " v2" : ""}`} data-domain={interactive && state.step.block_index ? state.domain : undefined}>
        <Header state={currentState} texts={currentTexts.header} ui={ui} remainingMs={remainingMs}
          onOpenReference={drawer ? () => setReferenceOpen((open) => !open) : undefined} referenceOpen={referenceOpen}
          viewLabel={currentState.step.type !== "background" ? null
            : backgroundView === "guide" ? "Session guide" : backgroundView === "information" ? "Study information" : null} />
        <main className="app" tabIndex={-1} ref={mainRef} aria-label="Current study step">
          {retrying && <div className="banner">{ui.connection_problem}</div>}
          {!state.problem && submissionStatus && <p className="notice" role="status">{submissionStatus}</p>}
          {!state.problem && lastSubmission && <p className="step-feedback" role="status">{lastSubmission}</p>}
          {!interactive && !state.problem && state.reference && state.step.type !== "reference_intro" &&
            <Reference key={`reference-${state.step.index}`} reference={state.reference} logger={logger} stepIndex={state.step.index} />}
          {renderStep()}
        </main>
        {drawer && (
          <ReferenceDrawer key={`drawer-${state.step.index}`} open={referenceOpen} onClose={() => setReferenceOpen(false)}
            reference={state.reference!} lesson={visualV3 ? undefined : state.lesson} domain={state.domain} stepIndex={state.step.index} logger={logger} />
        )}
        {toast}
      </div>
    </AssetProvider>
  );
}
