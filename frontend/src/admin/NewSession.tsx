// "New session": shows the next participant code and its default assignment, lets the experimenter
// override the order/rotation BEFORE creating the session, then shows the participant URL.

import { useEffect, useState } from "react";
import { createSession, previewNextSession, type NextSession, type SessionSummary } from "./adminApi";
import { BlocksTable } from "./SessionList";

const ORDER_LETTERS = ["A", "B", "C", "D", "E", "F"];

export default function NewSession({ onCreated }: { onCreated: (code: string) => void }) {
  const [orderLetter, setOrderLetter] = useState<string | null>(null); // null = default for the number
  const [rotation, setRotation] = useState<number | null>(null);
  const [preview, setPreview] = useState<NextSession | null>(null);
  const [created, setCreated] = useState<SessionSummary | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    previewNextSession(orderLetter, rotation)
      .then(setPreview)
      .catch(() => setPreview(null));
  }, [orderLetter, rotation, created]);

  async function create() {
    setBusy(true);
    try {
      const session = await createSession(orderLetter, rotation);
      setCreated(session);
      setCopied(false);
      setOrderLetter(null);
      setRotation(null);
      onCreated(session.code);
    } finally {
      setBusy(false);
    }
  }

  const participantUrl = created ? window.location.origin + created.url : "";

  return (
    <section className="card">
      <h2>New session</h2>
      {preview && (
        <>
          <p>
            Next participant: <strong>{preview.code}</strong>. Default assignment for number {preview.number}: order{" "}
            {preview.default_order_letter}, rotation {preview.default_rotation}.
          </p>
          <div className="admin-row">
            <label>
              Order{" "}
              <select value={orderLetter ?? ""} onChange={(e) => setOrderLetter(e.target.value || null)}>
                <option value="">default ({preview.default_order_letter})</option>
                {ORDER_LETTERS.map((letter) => (
                  <option key={letter} value={letter}>
                    {letter}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Rotation{" "}
              <select
                value={rotation ?? ""}
                onChange={(e) => setRotation(e.target.value === "" ? null : Number(e.target.value))}
              >
                <option value="">default ({preview.default_rotation})</option>
                {[0, 1, 2].map((r) => (
                  <option key={r} value={r}>
                    {r}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <BlocksTable blocks={preview.blocks} />
          <div className="actions">
            <button type="button" className="primary" disabled={busy} onClick={create}>
              Create session {preview.code}
            </button>
          </div>
        </>
      )}
      {created && (
        <div className="created-session">
          Session <strong>{created.code}</strong> created (order {created.order_letter}, rotation {created.rotation}).
          Participant URL:{" "}
          <a href={created.url} target="_blank" rel="noreferrer">
            {participantUrl}
          </a>{" "}
          <button
            type="button"
            onClick={() => navigator.clipboard.writeText(participantUrl).then(() => setCopied(true))}
          >
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      )}
    </section>
  );
}
