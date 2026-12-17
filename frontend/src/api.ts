// Calls to the backend API (backend/routes/participant.py).

import type { ChatEvent, ClientEvent, RunResult, SessionState, Texts, TutorState } from "./types";

const RETRY_DELAY_MS = 2000;

/** The server answered with an error status (404 unknown session, 409 step already submitted, ...). */
export class HttpError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** JSON request. Without a body it is a GET, with a body a POST (unless `method` says otherwise). */
export async function request<T>(path: string, body?: unknown, method?: string, keepalive?: boolean): Promise<T> {
  const response = await fetch(path, {
    keepalive,
    method: method ?? (body === undefined ? "GET" : "POST"),
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    throw new HttpError(response.status, await response.text());
  }
  return (await response.json()) as T;
}

/**
 * Repeat `action` until it succeeds. Network failures and server errors (5xx) are retried;
 * other errors (404, 409, ...) are thrown. `onRetry` is called before each new try.
 */
export async function withRetry<T>(action: () => Promise<T>, onRetry?: (error: unknown) => void): Promise<T> {
  for (;;) {
    try {
      return await action();
    } catch (error) {
      if (error instanceof HttpError && error.status < 500) throw error;
      onRetry?.(error);
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAY_MS));
    }
  }
}

export function sessionUrl(token: string, action: string): string {
  return `/api/session/${encodeURIComponent(token)}/${action}`;
}

export interface SubmitBody {
  step_index: number;
  answers?: string[]; // problem steps
  reason?: "submit" | "timeout"; // problem steps
  data?: Record<string, unknown>; // other steps
}

export const getTexts = () => request<Texts>("/api/texts");

export const getState = (token: string) => request<SessionState>(sessionUrl(token, "state"));

/** Submit the current step; the server answers with the next step's state. */
export const submitStep = (token: string, body: SubmitBody) => request<SessionState>(sessionUrl(token, "submit"), body);

/** The optional extra minute on the current practice problem (once per problem); returns the updated state. */
export const extendTime = (token: string, stepIndex: number) =>
  request<SessionState>(sessionUrl(token, "extend"), { step_index: stepIndex });

export const runCode = (token: string, stepIndex: number, answers: string[]) =>
  request<RunResult>(sessionUrl(token, "run"), { step_index: stepIndex, answers });

export const postEvents = (token: string, events: ClientEvent[]) =>
  request<{ stored: number }>(sessionUrl(token, "events"), { events }, "POST", true);

/**
 * Ask the tutor for one hint level, sending the current blanks. The server checks the block's mode and
 * returns every hint shown so far.
 */
export async function requestHelp(token: string, stepIndex: number, level: number, answers: string[]) {
  try {
    return await request<TutorState & { code?: "hint_cooldown" }>(sessionUrl(token, "help"), {
      step_index: stepIndex,
      level,
      answers,
      ts_client: Date.now(),
    });
  } catch (error) {
    if (error instanceof HttpError && error.status === 429) {
      const state = JSON.parse(error.message);
      if (state.code === "hint_cooldown") return state as TutorState & { code: "hint_cooldown" };
    }
    throw error;
  }
}

/**
 * Send a chat message to the version 1 chatbot and read the streamed reply (server-sent events).
 * `onEvent` is called for every event; aborting `signal` cancels the request (e.g. when the timer ends).
 */
export async function streamChat(
  token: string,
  body: { step_index: number; message: string; answers: string[] },
  onEvent: (event: ChatEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch(sessionUrl(token, "chat"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...body, ts_client: Date.now() }),
    signal,
  });
  if (!response.ok || !response.body) {
    throw new HttpError(response.status, await response.text());
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n"); // the last piece may be incomplete: keep it for the next read
    buffer = events.pop() ?? "";
    for (const event of events) {
      if (event.startsWith("data: ")) onEvent(JSON.parse(event.slice("data: ".length)) as ChatEvent);
    }
  }
}
