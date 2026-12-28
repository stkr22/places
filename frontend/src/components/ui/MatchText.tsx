/** A search result: its name, what it is, and where. */
export function MatchText({ name, kind, detail, onAccent = false }: { name: string; kind?: string; detail: string; onAccent?: boolean }) {
  return (
    <>
      <span className="flex items-start justify-between gap-3">
        <span className="min-w-0 break-words font-medium">{name}</span>{' '}
        {kind && <span className="mt-0.5 shrink-0 rounded-full bg-accent-soft px-2.5 text-sm leading-6 text-ink">{kind}</span>}
      </span>
      {detail && <span className={`block text-[0.95rem] ${onAccent ? '' : 'text-muted'}`}>{detail}</span>}
    </>
  );
}
