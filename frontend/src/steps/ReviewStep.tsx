import { useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { FormActions } from "./form";
import type { Transition } from "./Journey";

export function useViewHeading(view: string | boolean) {
  const heading = useRef<HTMLHeadingElement>(null);

  useLayoutEffect(() => {
    window.scrollTo(0, 0);
    heading.current?.focus({ preventScroll: true });
  }, [view]);

  return heading;
}

interface Props {
  title: string;
  children: ReactNode;
  transition: Transition;
  editLabel: string;
  onEdit: () => void;
  onSubmit: () => Promise<void>;
}

export default function ReviewStep({ title, children, transition, editLabel, onEdit, onSubmit }: Props) {
  const [busy, setBusy] = useState(false);
  const heading = useViewHeading("review");

  return (
    <section className="card narrow">
      <h1 tabIndex={-1} ref={heading}>{title}</h1>
      <p className="muted">You can still go back and make changes. Submitting saves these answers and moves the session forward.</p>
      {children}
      <div className="consent-actions">
        <button type="button" className="secondary" disabled={busy} onClick={onEdit}>{editLabel}</button>
        <FormActions
          buttonLabel={transition.label}
          detail={transition.detail}
          busy={busy}
          warning={null}
          onClick={() => {
            setBusy(true);
            void onSubmit();
          }}
        />
      </div>
    </section>
  );
}
