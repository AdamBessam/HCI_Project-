import { useRef, useState } from "react";

const draftKey = (token: string) => `hci-form-draft:${token}`;

function readDraft(token: string) {
  return JSON.parse(sessionStorage.getItem(draftKey(token)) ?? "null");
}

export function forgetPreviousForm(token: string, currentStep: number) {
  try {
    if (readDraft(token)?.stepIndex < currentStep) sessionStorage.removeItem(draftKey(token));
  } catch {
    // The form still works without browser storage.
  }
}

/** Local, same-tab recovery for the active untimed form. The server still owns submission. */
export function useFormDraft<T>(token: string, stepIndex: number, initial: T) {
  const [value, setValue] = useState<T>(() => {
    try {
      const draft = readDraft(token);
      if (draft?.stepIndex === stepIndex && draft.value !== undefined) return draft.value as T;
    } catch {
      // Ignore unavailable or malformed browser storage.
    }
    return initial;
  });
  const latest = useRef(value);

  function update(change: (old: T) => T) {
    const next = change(latest.current);
    latest.current = next;
    setValue(next);
    try {
      sessionStorage.setItem(draftKey(token), JSON.stringify({ stepIndex, value: next }));
    } catch {
      // The current view retains the answers in memory.
    }
  }

  return [value, update] as const;
}
