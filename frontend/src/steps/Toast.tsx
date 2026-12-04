// Short confirmation messages at the bottom of the screen ("Answers submitted", "Pasting is disabled..."). They
// disappear by themselves, never take the focus and never catch clicks. The region is always in the page, so screen
// readers announce each new message.

import { useCallback, useEffect, useRef, useState } from "react";

const TOAST_MS = 3000;

/** [the element to put in the page, show(text)] */
export function useToast(): [JSX.Element, (text: string) => void] {
  const [text, setText] = useState<string | null>(null);
  const timer = useRef(0);
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const show = useCallback((message: string) => {
    setText(message);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setText(null), TOAST_MS);
  }, []);

  const element = (
    <div className="toast-region" role="status" aria-live="polite">
      {text && <div className="toast">{text}</div>}
    </div>
  );
  return [element, show];
}
