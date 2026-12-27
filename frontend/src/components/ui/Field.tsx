import { useId } from 'react';
import type { ReactNode } from 'react';

/** Label, control and message. The render function receives the props that tie them together. */
export function Field({
  label,
  hint,
  error,
  children,
}: {
  label: string;
  hint?: string;
  error?: string;
  children: (props: { id: string; 'aria-describedby'?: string; 'aria-invalid'?: boolean }) => ReactNode;
}) {
  const id = useId();
  const message = error ?? hint;
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block font-medium">
        {label}
      </label>
      {children({ id, 'aria-describedby': message ? `${id}-message` : undefined, 'aria-invalid': !!error })}
      {message && (
        <p id={`${id}-message`} className={`mt-1.5 text-[0.95rem] ${error ? 'text-danger' : 'text-muted'}`}>
          {message}
        </p>
      )}
    </div>
  );
}
