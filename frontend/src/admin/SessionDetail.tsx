// One session: assignment, current step (with the "Skip current step" pilot tool), the protection counters, every
// attempt with its answers and per-step results, and the computed block metrics.

import { useCallback, useEffect, useState, type FormEvent } from "react";
import { deleteSession, getSession, skipStep, withdrawSession, type SessionDetail } from "./adminApi";
import { formatCost } from "./LlmStatusBox";
import { AwayWarning, BlocksTable, StatusPill, currentStepText, formatTime, integrityText } from "./SessionList";

const REFRESH_MS = 5000;
const METRIC_COLUMNS = [
  "block_index", "version", "subtopic", "pre_score", "train_score", "post_score", "learning_gain", "post_solved", "full_solution_share",
  "help_requests", "highest_level_max", "predicted", "gap", "perceived_control", "manip_check", "llm_messages",
  "llm_cost_usd", "needs_review",
];
const MCQ_METRIC_COLUMNS = [
  "block_index", "version", "subtopic", "pre_form", "post_form", "pre_score", "train_score", "post_score",
  "learning_gain", "time_pre_s", "time_post_s", "time_gain_s", "full_solution_share", "help_requests",
  "highest_level_max", "predicted", "gap", "perceived_control", "manip_check",
];

// {"a": 1, "b": {"c": [2, 3]}} -> [["a", "1"], ["b.c.1", "2"], ["b.c.2", "3"]], so answers show as table rows (as in answers.csv)
function flatten(value: unknown, prefix = ""): [string, string][] {
  const entries: [string, unknown][] | null = Array.isArray(value)
    ? value.map((item, i) => [String(i + 1), item])
    : value !== null && typeof value === "object"
      ? Object.entries(value)
      : null;
  if (entries === null) return [[prefix, value === null || value === undefined ? "" : String(value)]];
  return entries.flatMap(([key, item]) => flatten(item, prefix ? `${prefix}.${key}` : key));
}

interface Props {
  code: string;
  onChanged: () => void; // refresh the sessions list
  onDeleted: () => void;
}

export default function SessionDetailView({ code, onChanged, onDeleted }: Props) {
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [withdrawalOpen, setWithdrawalOpen] = useState(false);
  const [confirmationKey, setConfirmationKey] = useState("");
  const [pin, setPin] = useState("");
  const [withdrawalError, setWithdrawalError] = useState(false);
  const [withdrawing, setWithdrawing] = useState(false);

  const load = useCallback(() => {
    getSession(code)
      .then(setDetail)
      .catch(() => {});
  }, [code]);

  useEffect(() => {
    load();
    const interval = window.setInterval(load, REFRESH_MS);
    return () => window.clearInterval(interval);
  }, [load]);

  if (!detail) return null;
  const session = detail;

  async function skip() {
    const message = `Skip step ${currentStepText(session)} for ${code}? Nothing is stored for this step. Then refresh the participant's page.`;
    if (!window.confirm(message)) return;
    await skipStep(code, session.current_step).catch(() => {});
    load();
    onChanged();
  }

  async function remove() {
    const message =
      session.status === "created"
        ? `Delete session ${code}? It has not started, so no data is lost.`
        : `Delete session ${code} (${session.status.replace("_", " ")})? All attempts, questionnaire answers, and events for this session will be permanently deleted.`;
    if (!window.confirm(message)) return;
    await deleteSession(code);
    onDeleted();
  }

  async function withdraw(event: FormEvent) {
    event.preventDefault();
    setWithdrawing(true);
    setWithdrawalError(false);
    try {
      await withdrawSession(code, confirmationKey.trim(), pin);
      onDeleted();
    } catch {
      setWithdrawalError(true);
    } finally {
      setWithdrawing(false);
      setPin("");
    }
  }

  return (
    <section className="card">
      <header className="admin-header">
        <h2>
          Session {code} <StatusPill status={session.status} />
        </h2>
        {session.is_pilot === true
          ? <button type="button" className="danger" onClick={remove}>Delete pilot</button>
          : session.session_key && (
            <button type="button" onClick={() => setWithdrawalOpen((open) => !open)}>Withdrawal</button>
          )}
      </header>
      <p>
        {session.protocol_version ?? "Unknown protocol"} · {session.is_pilot === null ? "unknown pilot status" : session.is_pilot ? "Pilot" : "Study"}.
        Order {session.order_letter}, rotation {session.rotation}, TIME_SCALE {session.time_scale}. Created{" "}
        {formatTime(session.created_at_ms)}
        {session.started_at_ms && <>, started {formatTime(session.started_at_ms)}</>}
        {session.completed_at_ms && <>, completed {formatTime(session.completed_at_ms)}</>}. Participant URL:{" "}
        <a href={session.participant_url} target="_blank" rel="noreferrer">
          {session.participant_url}
        </a>
      </p>
      <p>Session identifier <code>{session.session_key ?? "unversioned"}</code></p>
      {withdrawalOpen && (
        <form className="card" onSubmit={withdraw}>
          <h3>Confirm withdrawal</h3>
          <p>Confirm the participant's request and check their session identifier. This permanently deletes their session
            from the app. Follow the withdrawal procedure for copies already exported.</p>
          <label className="question-label" htmlFor="withdrawal-key">Session identifier</label>
          <input id="withdrawal-key" value={confirmationKey} onChange={(event) => setConfirmationKey(event.target.value)} required />
          <label className="question-label" htmlFor="withdrawal-pin">Experimenter PIN</label>
          <input id="withdrawal-pin" type="password" value={pin} onChange={(event) => setPin(event.target.value)} required />
          {withdrawalError && <p role="alert">Withdrawal failed. Check the identifier and PIN.</p>}
          <button type="submit" className="danger" disabled={withdrawing || confirmationKey.trim() !== session.session_key}>
            Withdraw this session
          </button>
        </form>
      )}
      {(session.llm_messages > 0 || session.llm_errors > 0) && (
        <p>
          Chat with the version 1 chatbot: {session.llm_messages} message(s), estimated cost{" "}
          {formatCost(session.llm_cost_usd)}.
          {session.llm_errors > 0 && (
            <span className="llm-down"> {session.llm_errors} failed LLM call(s): see llm_error in events.csv.</span>
          )}
        </p>
      )}
      <p>
        Protection (training and post-test problems): {integrityText(session.integrity) || "nothing logged"}.{" "}
        <AwayWarning integrity={session.integrity} />
      </p>
      <BlocksTable blocks={session.blocks} forms={session.forms} />
      <div className="admin-row">
        <span>
          Current step: <strong>{currentStepText(session)}</strong>
        </span>
        {session.is_pilot === true && (
          <button type="button" onClick={skip} disabled={session.status === "completed"}>Skip current step</button>
        )}
      </div>

      <h3>Attempts</h3>
      {session.attempts.length === 0 ? (
        <p className="muted">No problem submitted yet.</p>
      ) : (
        <table className="admin-table">
          <thead>
            <tr>
              <th>Step</th>
              <th>Block</th>
              <th>Problem</th>
              <th>Answers</th>
              <th>Score</th>
              <th>{session.forms ? "All correct" : "Full program"}</th>
              <th>Reason</th>
              <th>Time</th>
            </tr>
          </thead>
          <tbody>
            {session.attempts.map((attempt) => (
              <tr key={attempt.id} className={attempt.needs_review ? "to-review" : undefined}>
                <td>{attempt.step_index}</td>
                <td>{attempt.block_index ?? ""}</td>
                <td>
                  {attempt.problem_id}
                  <div className="muted">{attempt.role}</div>
                </td>
                <td>
                  {attempt.answers.map((answer, i) => (
                    <div key={i} className="answer">
                      <span className={attempt.step_results[i] ? "ok" : "ko"}>{attempt.step_results[i] ? "✓" : "✗"}</span>{" "}
                      <code>{answer || "(empty)"}</code>
                    </div>
                  ))}
                </td>
                <td>
                  <strong>{attempt.score}</strong>
                  {attempt.score_provisional && <div className="pill review">Provisional</div>}
                  {attempt.grading_context && <div className="muted">{attempt.grading_context}</div>}
                </td>
                <td>
                  {attempt.full_program_passed ? "passes" : "fails"}
                  {attempt.needs_review && <div className="pill review">Needs review</div>}
                  {attempt.review_reasons?.map((reason) => <div key={reason}>{reason}</div>)}
                </td>
                <td>{attempt.submit_reason}</td>
                <td>{Math.round(attempt.duration_s)} s</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <h3>Block metrics (as in blocks.csv)</h3>
      <div className="table-scroll">
        <table className="admin-table compact">
          <thead>
            <tr>
              {(session.forms ? MCQ_METRIC_COLUMNS : METRIC_COLUMNS).map((column) => (
                <th key={column}>{column}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {session.block_metrics.map((row) => (
              <tr key={String(row.block_index)}>
                {(session.forms ? MCQ_METRIC_COLUMNS : METRIC_COLUMNS).map((column) => (
                  <td key={column}>{row[column] === null ? "" : String(row[column])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3>Questionnaire answers</h3>
      {session.responses.length === 0 ? (
        <p className="muted">No answers yet.</p>
      ) : (
        <div className="table-scroll">
          <table className="admin-table compact">
            <thead>
              <tr>
                <th>Step</th>
                <th>Screen</th>
                <th>Part</th>
                <th>Question</th>
                <th>Answer</th>
              </tr>
            </thead>
            <tbody>
              {session.responses.flatMap((response) =>
                flatten(response.data).map(([question, answer]) => (
                  <tr key={`${response.step_index}-${question}`}>
                    <td>{response.step_index}</td>
                    <td>{response.step_type}</td>
                    <td>{response.block_index ?? ""}</td>
                    <td>{question}</td>
                    <td>{answer}</td>
                  </tr>
                )),
              )}
            </tbody>
          </table>
        </div>
      )}

      <details>
        <summary>Session provenance</summary>
        {session.provenance ? (
          <table className="admin-table compact">
            <tbody>
              {flatten(session.provenance).map(([key, value]) => (
                <tr key={key}>
                  <th>{key}</th>
                  <td>{value}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="muted">Unversioned</p>
        )}
      </details>
    </section>
  );
}
