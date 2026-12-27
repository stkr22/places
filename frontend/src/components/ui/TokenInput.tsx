// Several short entries, such as tags or names. Comma and Enter add one.

import { useId, useState } from 'react';
import { X } from 'lucide-react';

interface Props {
  label: string;
  value: string[];
  onChange: (value: string[]) => void;
  suggestions?: string[];
  placeholder?: string;
}

const same = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();

export function TokenInput({ label, value, onChange, suggestions = [], placeholder }: Props) {
  const id = useId();
  const [text, setText] = useState('');
  const add = (entries: string[]) => {
    const next = [...value];
    for (const entry of entries.map((item) => item.trim()).filter(Boolean)) {
      if (!next.some((known) => same(known, entry))) next.push(entry);
    }
    setText('');
    if (next.length > value.length) onChange(next);
  };
  const open = suggestions
    .filter((item) => !value.some((known) => same(known, item)) && item.toLowerCase().includes(text.trim().toLowerCase()))
    .slice(0, 8);

  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block font-medium">
        {label}
      </label>
      <div className="field flex flex-wrap items-center gap-1.5 focus-within:border-accent">
        {value.map((item) => (
          <span key={item} className="inline-flex h-9 items-center rounded-full bg-accent-soft pl-3">
            {item}
            <button
              type="button"
              aria-label={`Remove ${item}`}
              className="flex h-9 w-9 items-center justify-center rounded-full"
              onClick={() => onChange(value.filter((known) => known !== item))}
            >
              <X className="h-4 w-4" />
            </button>
          </span>
        ))}
        <input
          id={id}
          value={text}
          enterKeyHint="done"
          autoComplete="off"
          placeholder={value.length === 0 ? placeholder : undefined}
          className="h-9 min-w-24 flex-1 bg-transparent outline-none placeholder:text-faint"
          onChange={(event) => {
            const parts = event.target.value.split(',');
            if (parts.length > 1) add(parts);
            else setText(event.target.value);
          }}
          onKeyDown={(event) => {
            if (event.key === 'Enter') {
              event.preventDefault();
              add([text]);
            } else if (event.key === 'Backspace' && !text && value.length > 0) {
              onChange(value.slice(0, -1));
            }
          }}
          // What was typed but not confirmed would otherwise be lost on saving.
          onBlur={() => add([text])}
        />
      </div>
      {open.length > 0 && (
        <div className="scrollbar-none -mx-5 mt-2 flex gap-1.5 overflow-x-auto px-5">
          {open.map((item) => (
            <button
              key={item}
              type="button"
              className="chip"
              // Keeps the focus, whose loss would first add the half-typed text.
              onPointerDown={(event) => event.preventDefault()}
              onClick={() => add([item])}
            >
              {item}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
