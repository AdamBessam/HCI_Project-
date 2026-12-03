// The list of sessions with their status, current step and chatbot use (refreshed every 5 s by AdminApp).

import type { Block, SessionSummary } from "./adminApi";
import { formatCost } from "./LlmStatusBox";

export function formatTime(ms: number | null): string {
  return ms === null ? "" : new Date(ms).toLocaleString([], { dateStyle: "short", timeStyle: "short" });
}

export function currentStepText(session: SessionSummary): string {
  const block = session.block_index ? `, block ${session.block_index}` : "";
  return `${session.current_step + 1}/${session.total_steps}: ${session.step_type}${block}`;
}

export function StatusPill({ status }: { status: string }) {
  return <span className={`pill ${status}`}>{status.replace("_", " ")}</span>;
}

export function BlocksTable({ blocks }: { blocks: Block[] }) {
  return (
    <table className="admin-table compact">
      <thead>
        <tr>
          <th>Block</th>
          <th>Version</th>
          <th>Subtopic</th>
        </tr>
      </thead>
      <tbody>
        {blocks.map(([version, subtopic], i) => (
          <tr key={i}>
            <td>{i + 1}</td>
            <td>{version}</td>
            <td>{subtopic}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

interface Props {
  sessions: SessionSummary[];
  selected: string | null;
  onSelect: (code: string) => void;
}

export default function SessionList({ sessions, selected, onSelect }: Props) {
  return (
    <section className="card">
      <h2>Sessions</h2>
      {sessions.length === 0 ? (
        <p className="muted">No session yet.</p>
      ) : (
        <table className="admin-table clickable">
          <thead>
            <tr>
              <th>Code</th>
              <th>Status</th>
              <th>Current step</th>
              <th>Order / rotation</th>
              <th>Started</th>
              <th>To review</th>
              <th>Chat (cost)</th>
            </tr>
          </thead>
          <tbody>
            {sessions.map((session) => (
              <tr
                key={session.code}
                className={session.code === selected ? "selected" : undefined}
                onClick={() => onSelect(session.code)}
              >
                <td>
                  <strong>{session.code}</strong>
                  {session.time_scale !== 1 && <span className="pill pilot">pilot</span>}
                </td>
                <td>
                  <StatusPill status={session.status} />
                </td>
                <td>{currentStepText(session)}</td>
                <td>
                  {session.order_letter} / {session.rotation}
                </td>
                <td>{formatTime(session.started_at_ms)}</td>
                <td>{session.needs_review_count > 0 && <span className="pill review">{session.needs_review_count}</span>}</td>
                <td>
                  {session.llm_messages > 0 && `${session.llm_messages} (${formatCost(session.llm_cost_usd)})`}
                  {session.llm_errors > 0 && <span className="pill review">LLM error × {session.llm_errors}</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
