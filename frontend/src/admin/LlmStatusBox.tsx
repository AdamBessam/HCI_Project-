// "LLM status" (SPEC §6.2.6): the version 1 chatbot's provider and model, whether the API key is set,
// whether a test prompt gets an answer (and how fast), and the estimated cost so far.

import type { LlmStatus } from "./adminApi";

interface Props {
  status: LlmStatus | null;
  testing: boolean;
  totalCostUsd: number;
  onTest: () => void;
}

export function formatCost(usd: number): string {
  return `$${usd.toFixed(usd < 1 ? 4 : 2)}`;
}

export default function LlmStatusBox({ status, testing, totalCostUsd, onTest }: Props) {
  const test = status?.last_test ?? null;
  let result = "not tested yet";
  if (testing) result = "testing...";
  else if (test?.reachable) result = `reachable (test prompt answered in ${test.latency_ms} ms)`;
  else if (test) result = `UNREACHABLE: ${test.error}`;

  return (
    <section className="card">
      <h2>LLM status (version 1 chatbot)</h2>
      {status && (
        <table className="admin-table compact">
          <tbody>
            <tr>
              <th>Provider / model</th>
              <td>
                {status.provider} / {status.model}
                {status.provider === "fake" && <span className="pill pilot">not for real sessions</span>}
              </td>
            </tr>
            {status.key_set !== null && (
              <tr>
                <th>API key</th>
                <td>{status.key_set ? "set (in memory only)" : "MISSING: restart with run.py and type the key"}</td>
              </tr>
            )}
            <tr>
              <th>Status</th>
              <td className={test && !test.reachable && !testing ? "llm-down" : undefined}>{result}</td>
            </tr>
            <tr>
              <th>Questions per participant</th>
              <td>{status.max_messages}</td>
            </tr>
            <tr>
              <th>Estimated cost so far</th>
              <td>{formatCost(totalCostUsd)}</td>
            </tr>
          </tbody>
        </table>
      )}
      <div className="actions">
        <button type="button" disabled={testing} onClick={onTest}>
          Test LLM
        </button>
      </div>
    </section>
  );
}
