// The code skeleton in a monospace block, with an inline text area for each {{n}} placeholder (SPEC §3.2).
// The inputs are in reading order, so Tab / Shift+Tab move between blanks; each one grows with its content and
// shows "…" while empty. Ctrl+Enter (Cmd+Enter on a Mac) runs the code.
// Paste and drop do nothing in the blanks: participants type their answers (SPEC §4.1).

import { useLayoutEffect, useRef, useState } from "react";
import { highlight } from "../highlight";

interface Props {
  skeleton: string;
  answers: string[];
  disabled: boolean;
  placeholder: string;
  onChange: (index: number, value: string) => void;
  onRun: () => void;
  onPasteBlocked: (index: number, action: "paste" | "drop") => void;
}

const MIN_WIDTH_CH = 10;

export default function CodeWithBlanks(props: Props) {
  const { skeleton, answers, disabled, placeholder, onChange, onRun, onPasteBlocked } = props;
  // "a {{0}} b {{1}}".split(...) gives ["a ", "0", " b ", "1", ""]: odd positions are blank numbers.
  const parts = skeleton.split(/\{\{(\d+)\}\}/);
  const editor = useRef<HTMLPreElement>(null);
  const [overflow, setOverflow] = useState(false);

  useLayoutEffect(() => {
    const frame = editor.current;
    if (!frame) return;
    const measure = () => {
      const overflowing = frame.scrollHeight > frame.clientHeight + 1;
      setOverflow(overflowing);
      const active = document.activeElement;
      if (!overflowing || !(active instanceof HTMLTextAreaElement) || !frame.contains(active)) return;

      // Output can shrink the editor while the keyboard stays in a blank.
      const bounds = frame.getBoundingClientRect();
      const field = active.getBoundingClientRect();
      const inset = frame.clientTop + 4; // Leave room for the focus outline.
      const top = bounds.top + inset;
      const bottom = bounds.top + frame.clientHeight + frame.clientTop - 4;
      if (field.top < top) frame.scrollTop += field.top - top;
      else if (field.bottom > bottom) frame.scrollTop += Math.min(field.bottom - bottom, field.top - top);
    };
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(frame);
    return () => observer.disconnect();
  }, [answers]);

  return (
    <>
      <pre className="code" ref={editor} tabIndex={overflow ? 0 : undefined}
        aria-label={overflow ? "Python code. Scroll inside this area for more lines." : undefined}>
        <code>
          {parts.map((part, position) => {
            if (position % 2 === 0) return <span key={position}>{highlight(part)}</span>;
            const index = Number(part);
            const value = answers[index] ?? "";
            return (
              <textarea
                key={position}
                className="blank"
                aria-label={`Blank ${index + 1}`}
                aria-keyshortcuts="Control+Enter Meta+Enter"
                value={value}
                placeholder={placeholder}
                disabled={disabled}
                rows={1}
                maxLength={500}
                autoComplete="off"
                autoCorrect="off"
                autoCapitalize="off"
                spellCheck={false}
                style={{ width: `${Math.max(MIN_WIDTH_CH, value.length + 2)}ch` }}
                onChange={(event) => onChange(index, event.target.value.replace(/[\r\n]/g, ""))}
                onKeyDown={(event) => {
                  if (event.key !== "Enter") return;
                  event.preventDefault(); // a blank is one line
                  if (event.ctrlKey || event.metaKey) onRun();
                }}
                onPaste={(event) => {
                  event.preventDefault();
                  onPasteBlocked(index, "paste");
                }}
                onDrop={(event) => {
                  event.preventDefault();
                  onPasteBlocked(index, "drop");
                }}
              />
            );
          })}
        </code>
      </pre>
      {overflow && <p className="editor-overflow">Scroll inside the editor for more lines.</p>}
    </>
  );
}
