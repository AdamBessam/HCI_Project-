// The participant's session. Asks the server "what is my current step?" and renders it by type.
// The server decides everything (order, timers); this component never goes back a step.

import { useCallback, useEffect, useState } from "react";
import { HttpError, getState, getTexts, submitStep, withRetry, type SubmitBody } from "./api";
import type { EventLogger } from "./events";
import BackgroundStep from "./steps/BackgroundStep";
import BreakStep from "./steps/BreakStep";
import ConsentStep from "./steps/ConsentStep";
import DebriefStep from "./steps/DebriefStep";
import PredictionStep from "./steps/PredictionStep";
import ProblemStep from "./steps/ProblemStep";
import QuestionnaireStep from "./steps/QuestionnaireStep";
import { InfoStep, Message } from "./steps/SimpleSteps";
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
      } catch (error) {
        if (error instanceof HttpError && error.status === 409) reloadState();
        else setFatalError(errorMessage(error));
      }
    },
    [state, token, reloadState],
  );

  // Log when the participant leaves the page or comes back (e.g. switches to another window).
  const stepIndex = state?.step.index ?? null;
  useEffect(() => {
    const onVisibilityChange = () => logger.log("visibility_changed", stepIndex, { hidden: document.hidden });
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => document.removeEventListener("visibilitychange", onVisibilityChange);
  }, [logger, stepIndex]);

  if (fatalError) return <Message text={fatalError} />;
  if (!state || !texts) {
    return <Message text={retrying ? FALLBACK_CONNECTION_TEXT : "Loading..."} />;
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
        return <ConsentStep key={key} texts={currentTexts.consent} onSubmit={submitAnswers} />;
      case "background":
        return <BackgroundStep key={key} texts={currentTexts.background} ui={ui} onSubmit={submitAnswers} />;
      case "tutorial":
      case "training":
      case "post_test":
        return (
          <ProblemStep
            key={key}
            token={token}
            state={currentState}
            texts={ui}
            tutorTexts={currentTexts.tutor}
            logger={logger}
            onSubmit={submit}
          />
        );
      case "version_intro":
        return (
          <InfoStep
            key={key}
            text={currentTexts.version_intro[step.version!]}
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
            askManipCheck={currentState.ask_manip_check}
            onSubmit={submitAnswers}
          />
        );
      case "break":
        return (
          <BreakStep
            key={key}
            remainingMs={currentState.remaining_ms ?? 0}
            texts={currentTexts.break}
            ui={ui}
            onSubmit={submitAnswers}
          />
        );
      case "debrief":
        return <DebriefStep key={key} texts={currentTexts.debrief} onSubmit={submitAnswers} />;
      case "done":
        return <InfoStep key={key} text={currentTexts.done} />;
    }
  }

  return (
    <div className="app">
      {retrying && <div className="banner">{ui.connection_problem}</div>}
      {renderStep()}
    </div>
  );
}
