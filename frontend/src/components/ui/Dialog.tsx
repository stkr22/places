// A sheet from the bottom on phones, a centred window on desktop. The native
// element brings focus handling, Escape and the backdrop.

import { useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { X } from 'lucide-react';

import { useModal } from '../../lib/openDialogs';

interface DialogProps {
  title: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
}

export function Dialog({ title, onClose, children, footer }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);
  // A selection of text that ends on the backdrop is no click on it.
  const pressedBackdrop = useRef(false);
  useModal(ref);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      className="m-0 mt-auto flex max-h-[88dvh] w-full max-w-none flex-col rounded-t-2xl bg-surface p-0 shadow-sheet transition-transform duration-200 starting:translate-y-8 motion-reduce:transition-none md:m-auto md:max-w-lg md:rounded-2xl"
      onCancel={(event) => {
        // React also passes on the event of a question that was opened from this dialog.
        if (event.target !== event.currentTarget) return;
        event.preventDefault();
        onClose();
      }}
      onPointerDown={(event) => {
        pressedBackdrop.current = event.target === ref.current;
      }}
      onClick={(event) => {
        if (event.target === ref.current && pressedBackdrop.current) onClose();
      }}
    >
      <header className="flex items-center justify-between gap-2 py-3 pl-5 pr-2">
        <h2 className="section-title">{title}</h2>
        <button type="button" aria-label="Close" className="btn-icon" onClick={onClose}>
          <X className="h-5 w-5" />
        </button>
      </header>
      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pb-5">{children}</div>
      {footer && (
        <footer className="flex gap-2 border-t border-line px-5 pb-[max(0.75rem,env(safe-area-inset-bottom))] pt-3 *:flex-1">{footer}</footer>
      )}
    </dialog>
  );
}

/** A button that asks before it deletes. */
export function DeleteButton({
  label,
  question,
  detail,
  onConfirm,
  iconOnly,
  subject,
}: {
  label: string;
  question: string;
  detail?: string;
  onConfirm: () => Promise<unknown>;
  iconOnly?: ReactNode;
  /** Tells buttons with the same label apart, for screen readers. */
  subject?: string;
}) {
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string>();

  const confirm = async () => {
    setBusy(true);
    setFailure(undefined);
    try {
      await onConfirm();
      setAsking(false);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : 'That did not work. Try again.');
    }
    setBusy(false);
  };

  // It can't be stopped any more, so closing the question would pretend something.
  const keep = () => {
    if (!busy) setAsking(false);
  };

  return (
    <>
      <button type="button" aria-label={iconOnly ? [label, subject].filter(Boolean).join(' ') : undefined} className={iconOnly ? 'btn-icon' : 'btn-danger'} onClick={() => setAsking(true)}>
        {iconOnly ?? label}
      </button>
      {asking && (
        <Dialog
          title={question}
          onClose={keep}
          footer={
            <>
              <button type="button" className="btn-secondary" disabled={busy} onClick={keep}>
                Keep
              </button>
              <button type="button" className="btn-primary bg-danger text-surface hover:bg-danger" disabled={busy} onClick={() => void confirm()}>
                {label}
              </button>
            </>
          }
        >
          <p className="text-muted">{detail ?? 'This can’t be undone.'}</p>
          {failure && (
            <p role="alert" className="mt-3 text-danger">
              {failure}
            </p>
          )}
        </Dialog>
      )}
    </>
  );
}
