// The participant's session. Asks the server "what is my current step?" and renders it by type, under the header
// (part, step, timer, progress) that every screen shares (SPEC §3.2).
// The server decides everything (order, timers); this component never goes back a step.

import { useCallback, useEffect, useState } from "react";
import { HttpError, getState, getTexts, submitStep, withRetry, type SubmitBody } from "./api";
import type { EventLogger } from "./events";
import { useWindowActive } from "./protection";
import BackgroundStep from "./steps/BackgroundStep";
import BreakStep from "./steps/BreakStep";
import ConsentStep from "./steps/ConsentStep";
import DebriefStep from "./steps/DebriefStep";
import Header from "./steps/Header";
import PredictionStep from "./steps/PredictionStep";
import ProblemStep from "./steps/ProblemStep";
import QuestionnaireStep from "./steps/QuestionnaireStep";
import { InfoStep, Message } from "./steps/SimpleSteps";
import { useStepCountdown } from "./steps/Timer";
import { useToast } from "./steps/Toast";
import VersionIntroStep from "./steps/VersionIntroStep";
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
  const [fatalError, setFatalError] = useState<string | null>(null);
  const [toast, showToast] = useToast();

  const reloadState = useCallback(() => {
    withRetry(() => getState(token), () => setRetrying(true))
      .then((next) => {
        setRetrying(false);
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

  const stepIndex = state?.step.index;
  useEffect(() => {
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
          () => setRetrying(true),
        );
        setRetrying(false);
        setState(next);
        if (next.submit_reason && texts) showToast(next.submit_reason === "timeout" ? texts.ui.timeout_submitted : texts.ui.submitted);
      } catch (error) {
        if (error instanceof HttpError && error.status === 409) reloadState();
        else setFatalError(errorMessage(error));
      }
    },
    [state, texts, token, reloadState, showToast],
  );

  // Logs when the participant leaves the window and comes back, on every step (SPEC §4.1). Problem screens hide
  // their content while the window is not active.
  const windowActive = useWindowActive(logger, state?.step.index ?? null);
  // One countdown for the current step: the header shows it, the problem screen submits at 0.
  const remainingMs = useStepCountdown(state?.step.index ?? null, state?.remaining_ms ?? null);

  if (fatalError) return <Message text={fatalError} />;
  if (!state || !texts) {
    return <Message text={retrying ? FALLBACK_CONNECTION_TEXT : "Loading..."} busy />;
  }

  const currentState = state;
  const currentTexts = texts;
  const ui = texts.ui;
  const submitAnswers = (data: Record<string, unknown>) => submit({ data });

  // One screen per step type. `key` makes React create a fresh screen for every step.
  function renderStep(): JSX.Element {
    const step = currentState.step;
    const key = step.index;
    switch (step.type) {
      case "consent":
        return <ConsentStep key={key} texts={currentTexts.consent} onSubmit={submitAnswers}
          participantCode={currentState.participant_code} sessionKey={currentState.session_key} />;
      case "background":
        return <BackgroundStep key={key} texts={currentTexts.background} guide={currentTexts.guide} ui={ui} onSubmit={submitAnswers} />;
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
            texts={ui}
            tutorTexts={currentTexts.tutor}
            protectionTexts={currentTexts.protection}
            windowActive={windowActive}
            logger={logger}
            onToast={showToast}
            onSubmit={submit}
          />
        );
      case "version_intro":
        return (
          <VersionIntroStep
            key={key}
            version={step.version!}
            text={currentTexts.version_intro[step.version!]}
            tutorTexts={currentTexts.tutor}
            button={ui.start_button}
            onContinue={() => submit({})}
          />
        );
      case "prediction":
        return <PredictionStep key={key} texts={currentTexts.prediction} ui={ui} onSubmit={submitAnswers} />;
      case "questionnaire":
        return (
          <QuestionnaireStep
            key={key}
            texts={currentTexts.questionnaire}
            ui={ui}
            onSubmit={submitAnswers}
          />
        );
      case "break":
        return (
          <BreakStep key={key} remainingMs={remainingMs ?? 0} texts={currentTexts.break} ui={ui} onSubmit={submitAnswers} />
        );
      case "debrief":
        return <DebriefStep key={key} texts={currentTexts.debrief} onSubmit={submitAnswers}
          participantCode={currentState.participant_code} sessionKey={currentState.session_key} />;
      case "done":
        return <InfoStep key={key} text={currentTexts.done} />;
    }
  }

  return (
    <>
      <Header state={currentState} texts={currentTexts.header} ui={ui} remainingMs={remainingMs} />
      <main className="app">
        {retrying && <div className="banner">{ui.connection_problem}</div>}
        {renderStep()}
      </main>
      {toast}
    </>
  );
}
