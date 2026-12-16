"""The version 1 chatbot during training (SPEC §6.2): checks, prompt, streaming, logging.

The historical chat route called prepare_turn() under the session lock, then
streams stream_turn() to the browser as server-sent events, one JSON object per event:
    {"type": "delta", "text": "..."}          the next piece of the reply
    {"type": "done", "limit_reached": bool}   the reply is complete
    {"type": "error"}                         the call failed: the browser says "temporarily unavailable"
    {"type": "limit"}                         the question limit was already reached (nothing was sent)

When the exchange ends (complete, failed, or cancelled because the timer ran out or the page was left),
record_turn() logs one `llm_message` event: the participant's text, the full reply, the model, the prompt
version, the latency, the token counts, the error, `cancelled` and `contains_solution`. A failed call also
logs `llm_error` (the admin page flags the session); reaching the question limit logs `llm_limit_reached`.

`contains_solution` is True if one of the reply's Python code blocks passes all the problem's hidden tests
in the code runner. It is computed in a background thread after the reply, so it never slows the chat; until
then the event says null.
"""

import json
import re
import sys
import threading
import time
from contextlib import aclosing
from dataclasses import dataclass

from sqlalchemy.engine import Engine
from sqlmodel import Session, col, select

from backend import config, llm, sessions
from backend.content import BLANK_PATTERN, Problem, clean_answer, fill_skeleton, load_prompts
from backend.models import Event, Participant
from backend.scoring import passes_all_tests

MAX_MESSAGE_LENGTH = 1000  # characters (SPEC §6.2.1)
CODE_BLOCK = re.compile(r"```[ \t]*(?:python3?|py)?[ \t]*\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)


class ChatLimitReached(Exception):
    """The participant already sent LLM_MAX_MESSAGES_PER_STUDENT messages."""


@dataclass
class ChatTurn:
    """One message being answered: everything the stream needs (it cannot use the request's database session)."""

    bind: Engine  # the database to log into when the reply is over
    participant_id: int
    token: str
    step_index: int
    problem: Problem
    participant_text: str
    messages: list[dict]  # what the LLM receives: system prompt, this problem's history, the new message
    prompt_version: str
    deadline_ms: int | None  # end of the problem's timer
    ts_client: int | None  # when the browser sent the message


# --- before the call ---------------------------------------------------------------------------------------


def system_prompt(template: str, problem: Problem, answers: list[str]) -> str:
    """The prompt of content/llm_prompts.json with the problem and the participant's current blanks filled in."""
    shown = sessions.public_problem(problem)
    statement = f"{problem.title}\n{problem.statement}\nExample: {shown['example_call']} returns {shown['example_result']}"
    if problem.example_note:
        statement += f" ({problem.example_note})"
    skeleton = BLANK_PATTERN.sub(lambda match: f"____{int(match.group(1)) + 1}____", problem.skeleton)
    blanks = "\n".join(f"Blank {i + 1}: {clean_answer(answer) or '(empty)'}" for i, answer in enumerate(answers))
    return (
        template.replace("{statement}", statement)
        .replace("{skeleton}", f"```python\n{skeleton.rstrip()}\n```")
        .replace("{blanks}", blanks)
    )


def prepare_turn(db: Session, participant: Participant, problems, step_index: int, text: str, answers: list[str],
                 ts_client: int | None) -> ChatTurn:
    """Check that this message can be sent now, and build what the LLM receives. Call it under the session lock.

    Raises StepConflict (not the current problem), ChatNotAllowed (no chat here), ValueError (empty message)
    or ChatLimitReached.
    """
    step = sessions.current_step(participant)
    if step_index != participant.current_step:
        raise sessions.StepConflict("This problem is over.")
    if not sessions.is_chat_step(step):
        raise sessions.ChatNotAllowed("The chat only exists in the training problems of version 1 (answer_first).")
    text = text.strip()
    if not text:
        raise ValueError("The message is empty.")
    if sessions.chat_limit_reached(db, participant):
        raise ChatLimitReached()

    problem = problems[step["problem_id"]]
    prompts = load_prompts()
    history = [{"role": m["role"], "content": m["text"]} for m in sessions.chat_history(db, participant, step_index)]
    messages = [
        {"role": "system", "content": system_prompt(prompts["system_prompt"], problem, answers)},
        *history,
        {"role": "user", "content": text},
    ]
    return ChatTurn(
        bind=db.get_bind(),
        participant_id=participant.id,
        token=participant.token,
        step_index=step_index,
        problem=problem,
        participant_text=text,
        messages=messages,
        prompt_version=str(prompts["version"]),
        deadline_ms=sessions.deadline_ms(participant, db),
        ts_client=ts_client,
    )


# --- the call ------------------------------------------------------------------------------------------------


def sse(data: dict) -> str:
    """One server-sent event."""
    return f"data: {json.dumps(data)}\n\n"


async def limit_stream():
    yield sse({"type": "limit"})


async def stream_turn(turn: ChatTurn):
    """Stream the reply to the browser, then log the exchange (also when it fails or is cancelled)."""
    started = time.monotonic()
    pieces: list[str] = []
    tokens: tuple[int | None, int | None] = (None, None)
    error = None
    finished = False  # complete or failed; still False if cancelled (timer over, page left)
    limit_reached = False
    try:
        solution = fill_skeleton(turn.problem.skeleton, turn.problem.reference_blanks)  # used by the fake provider only
        async with aclosing(llm.get_provider().stream(turn.messages, solution)) as chunks:
            async for chunk in chunks:
                if chunk.text:
                    pieces.append(chunk.text)
                    yield sse({"type": "delta", "text": chunk.text})
                if chunk.tokens_in is not None or chunk.tokens_out is not None:
                    tokens = (chunk.tokens_in, chunk.tokens_out)
                if turn.deadline_ms is not None and sessions.now_ms() > turn.deadline_ms:
                    break  # the problem's time is over: stop here (logged as cancelled)
            else:
                finished = True
    except llm.LLMError as exc:
        error, finished = str(exc), True
    except Exception as exc:  # a bug must not leave the participant waiting
        error, finished = f"unexpected {type(exc).__name__}", True
    finally:
        latency_ms = round((time.monotonic() - started) * 1000)
        limit_reached = record_turn(turn, "".join(pieces), tokens, error, cancelled=not finished, latency_ms=latency_ms)
    if error:
        yield sse({"type": "error"})
    elif finished:
        yield sse({"type": "done", "limit_reached": limit_reached})


# --- after the call -----------------------------------------------------------------------------------------


def record_turn(turn: ChatTurn, reply: str, tokens, error: str | None, cancelled: bool, latency_ms: int) -> bool:
    """Log the exchange (llm_message, plus llm_error / llm_limit_reached). Returns True if the limit is now reached."""
    has_code = bool(code_blocks(reply))
    payload = {
        "participant_text": turn.participant_text,
        "assistant_text": reply,
        "provider": config.LLM_PROVIDER,
        "model": config.LLM_MODEL if config.LLM_PROVIDER != "fake" else "fake",
        "prompt_version": turn.prompt_version,
        "latency_ms": latency_ms,
        "tokens_in": tokens[0],
        "tokens_out": tokens[1],
        "error": error,
        "cancelled": cancelled,
        "contains_solution": None if has_code else False,  # null until the background check is done
    }
    with sessions.session_lock(turn.token), Session(turn.bind) as db:
        participant = db.get(Participant, turn.participant_id)
        was_reached = sessions.chat_limit_reached(db, participant)
        message = sessions.log_event(db, participant, "llm_message", payload, turn.step_index, turn.ts_client)
        if error:
            sessions.log_event(db, participant, "llm_error", {"error": error}, turn.step_index)
        now_reached = sessions.chat_limit_reached(db, participant)
        if now_reached and not was_reached:
            sessions.log_event(db, participant, "llm_limit_reached", {"limit": config.LLM_MAX_MESSAGES_PER_STUDENT}, turn.step_index)
        db.commit()
        message_id = message.id
    if has_code:
        start_solution_check(turn.bind, message_id, turn.problem, reply)
    return now_reached


def code_blocks(text: str) -> list[str]:
    """The Python code blocks (```python ... ``` or ``` ... ```) of a reply."""
    return [match.group(1) for match in CODE_BLOCK.finditer(text)]


def contains_solution(reply: str, problem: Problem) -> bool:
    """True if one of the reply's code blocks passes all the problem's hidden tests (run in the code runner)."""
    return any(passes_all_tests(block, problem) for block in code_blocks(reply))


_solution_checks: list[threading.Thread] = []


def start_solution_check(bind: Engine, event_id: int, problem: Problem, reply: str) -> None:
    thread = threading.Thread(target=save_solution_check, args=(bind, event_id, problem, reply), daemon=True)
    _solution_checks.append(thread)
    thread.start()


def save_solution_check(bind: Engine, event_id: int, problem: Problem, reply: str) -> None:
    try:
        found = contains_solution(reply, problem)
        with Session(bind) as db:
            event = db.get(Event, event_id)
            event.payload = {**event.payload, "contains_solution": found}  # a new dict, so that it is saved
            db.add(event)
            db.commit()
    except Exception as exc:  # never crash the server for this; the event keeps contains_solution = null
        print(f"contains_solution check failed for event {event_id}: {exc!r}", file=sys.stderr)


def wait_for_solution_checks() -> None:
    """Wait until every background check is done (tests, before reading the events)."""
    while _solution_checks:
        _solution_checks.pop().join()


# --- admin page ----------------------------------------------------------------------------------------------


def llm_usage(db: Session) -> dict[int, dict]:
    """Per participant id: chat messages, failed calls and estimated cost in USD."""
    events = db.exec(select(Event).where(col(Event.type).in_(["llm_message", "llm_error"]))).all()
    usage: dict[int, dict] = {}
    for event in events:
        row = usage.setdefault(event.participant_id, {"llm_messages": 0, "llm_errors": 0, "llm_cost_usd": 0.0})
        if event.type == "llm_error":
            row["llm_errors"] += 1
        else:
            row["llm_messages"] += 1
            row["llm_cost_usd"] += llm.cost_usd(event.payload.get("tokens_in"), event.payload.get("tokens_out"))
    return usage
