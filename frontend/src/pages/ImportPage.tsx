import { useEffect, useEffectEvent, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router';
import { ArrowLeft, FileUp, LoaderCircle } from 'lucide-react';

import { api } from '../api/client';
import { importPlaces } from '../api/mutations';
import { categoriesQuery, lookupQuery } from '../api/queries';
import { queryClient } from '../api/queryClient';
import type { Candidate, CategoryRead, ImportEntry, ImportPreview } from '../api/types';
import { useToast } from '../components/Toast';
import { Stars } from '../components/ui/Stars';
import { formatDay, plural } from '../lib/format';
import { useTitle } from '../lib/useTitle';
import { useUnsaved } from '../lib/useUnsaved';

interface Row {
  entry: ImportEntry;
  include: boolean;
  visited: boolean;
  categoryId: string;
  /** For saved lists, which come without coordinates. Undefined until looked up. */
  candidates?: Candidate[];
  /** The lookup didn't answer, which says nothing about the address. */
  failed?: boolean;
  choice: number;
}

export function ImportPage() {
  const navigate = useNavigate();
  const { notify } = useToast();
  useTitle('Import from Google');
  const { data: categories = [] } = useQuery(categoriesQuery);
  const [preview, setPreview] = useState<ImportPreview>();
  const [rows, setRows] = useState<Row[]>([]);
  const [collection, setCollection] = useState('');

  const read = useMutation({
    mutationFn: async (file: File) => {
      const form = new FormData();
      form.set('file', file);
      return { file, preview: await api<ImportPreview>('/api/v1/import/preview', { method: 'POST', body: form }) };
    },
    onSuccess: ({ file, preview: next }) => {
      const other = categories.find(({ name }) => name === 'Other') ?? categories[0];
      setPreview(next);
      setCollection(next.kind === 'list' ? file.name.replace(/\.csv$/i, '') : '');
      setRows(
        next.entries.map((entry) => ({
          entry,
          // Whether it is the same place only the user can tell; adding it twice would be the worse guess.
          include: !entry.similar_place,
          // A review proves a visit. The other files don't say.
          visited: next.kind === 'reviews',
          categoryId: other?.id ?? '',
          choice: 0,
        })),
      );
    },
  });

  const change = (index: number, patch: Partial<Row>) => setRows((all) => all.map((row, position) => (position === index ? { ...row, ...patch } : row)));

  // One lookup at a time: the free service behind it rejects bursts.
  const next = rows.findIndex((row) => row.entry.lat === null && !row.candidates && !row.failed);
  const lookUp = useEffectEvent(async (index: number, isCurrent: () => boolean) => {
    const row = rows[index];
    if (!row) return;
    const candidates = await queryClient.fetchQuery(lookupQuery(row.entry.name)).catch(() => undefined);
    if (!isCurrent()) return;
    if (!candidates) change(index, { failed: true });
    // Never ticks an entry, which may have been left out on purpose.
    else change(index, candidates.length > 0 ? { candidates } : { candidates, include: false });
  });
  useEffect(() => {
    if (next < 0) return;
    let current = true;
    void lookUp(next, () => current);
    return () => {
      current = false;
    };
    // The entry as well: another file may be chosen while the same row is looked up.
  }, [next, rows[next]?.entry]);

  const { question, release } = useUnsaved(rows.length > 0);
  const unanswered = rows.filter((row) => row.failed);

  const locate = (row: Row) => {
    if (row.entry.lat !== null && row.entry.lon !== null) return { lat: row.entry.lat, lon: row.entry.lon, address: row.entry.address };
    return row.candidates?.[row.choice];
  };
  const chosen = rows.filter((row) => row.include && locate(row));

  const store = useMutation({
    mutationFn: () =>
      importPlaces(
        chosen.map((row) => {
          const { lat, lon, address } = locate(row)!;
          return {
            name: row.entry.name,
            address,
            lat,
            lon,
            category_id: row.categoryId,
            notes: row.entry.notes,
            status: row.visited ? 'visited' : 'explore',
            stars: row.visited ? row.entry.stars : null,
            visited_on: row.visited ? row.entry.visited_on : null,
          };
        }),
        collection.trim(),
      ),
    onSuccess: (result) => {
      notify(`${plural(result.places_added, 'place')} added${result.unchanged > 0 ? `, ${result.unchanged} already known` : ''}`);
    },
  });
  const leave = () => {
    release();
    void navigate('/');
  };

  return (
    <>
      {question}
      <Link to="/settings" className="-ml-2 inline-flex min-h-11 items-center gap-2 px-2 text-muted hover:text-ink">
        <ArrowLeft className="h-5 w-5" />
        Settings
      </Link>
      <h1 className="page-title">Import from Google</h1>
      <p className="mb-5 mt-1 text-muted">
        Order an export at{' '}
        <a href="https://takeout.google.com" target="_blank" rel="noreferrer" className="underline underline-offset-4">
          takeout.google.com
        </a>{' '}
        with “Maps (your places)” and “Saved”. Unpack it and choose Saved Places.json, Reviews.json or one of the .csv lists. You check everything before it is stored.
      </p>
      <label className="btn-secondary w-full cursor-pointer focus-within:outline-2 focus-within:outline-accent md:w-auto">
        {read.isPending ? <LoaderCircle className="h-5 w-5 animate-spin" /> : <FileUp className="h-5 w-5" />}
        {preview ? 'Choose another file' : 'Choose a file'}
        <input
          type="file"
          accept=".json,.geojson,.csv,application/json,text/csv"
          className="sr-only"
          disabled={read.isPending || categories.length === 0}
          onChange={(event) => {
            const file = event.target.files?.[0];
            event.target.value = '';
            if (file) read.mutate(file);
          }}
        />
      </label>

      {preview && (
        <section className="mt-8">
          <h2 className="section-title">{plural(rows.length, 'place')} found</h2>
          {preview.skipped > 0 && <p className="text-muted">{plural(preview.skipped, 'entry', 'entries')} left out, because the name or position is missing.</p>}
          {next >= 0 && (
            <p role="status" className="flex items-center gap-2 text-muted">
              <LoaderCircle className="h-4 w-4 animate-spin" />
              Looking up addresses, {next + 1} of {rows.length}
            </p>
          )}
          {unanswered.length > 0 && next < 0 && (
            <div role="alert" className="mt-3 flex flex-wrap items-center gap-3 rounded-xl bg-accent-soft p-4">
              <p className="flex-1">The address lookup didn’t answer for {plural(unanswered.length, 'place')}.</p>
              <button type="button" className="btn-secondary" onClick={() => setRows(rows.map((row) => ({ ...row, failed: false })))}>
                Try again
              </button>
            </div>
          )}
          <div className="my-4 flex flex-col gap-4 md:flex-row md:items-end">
            <label className="flex-1">
              <span className="mb-1.5 block font-medium">Put them in a collection</span>
              <input value={collection} maxLength={200} placeholder="None" className="field" onChange={(event) => setCollection(event.target.value)} />
            </label>
            <CategorySelect label="Category for all" categories={categories} value="" onChange={(categoryId) => setRows(rows.map((row) => ({ ...row, categoryId })))} />
          </div>
          {preview.kind !== 'reviews' && (
            <div className="mb-4 flex flex-wrap items-center gap-2">
              <span>Mark all as</span>
              <button type="button" className="chip" onClick={() => setRows(rows.map((row) => ({ ...row, visited: true })))}>
                Been there
              </button>
              <button type="button" className="chip" onClick={() => setRows(rows.map((row) => ({ ...row, visited: false })))}>
                Want to go
              </button>
            </div>
          )}
          <ul className="card divide-y divide-line">
            {rows.map((row, index) => (
              <EntryRow key={index} row={row} categories={categories} onChange={(patch) => change(index, patch)} />
            ))}
          </ul>
          <div className="sticky bottom-0 -mx-5 bg-canvas px-5 py-3">
            <button type="button" className="btn-primary w-full" disabled={chosen.length === 0 || next >= 0 || store.isPending} onClick={() => store.mutate(undefined, { onSuccess: leave })}>
              {store.isPending ? 'Importing' : `Import ${plural(chosen.length, 'place')}`}
            </button>
          </div>
        </section>
      )}
    </>
  );
}

function CategorySelect({ label, categories, value, onChange }: { label: string; categories: CategoryRead[]; value: string; onChange: (id: string) => void }) {
  return (
    <label>
      <span className="mb-1.5 block font-medium">{label}</span>
      <select value={value} className="field" onChange={(event) => onChange(event.target.value)}>
        {!value && <option value="">Choose</option>}
        {categories.map(({ id, name }) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}

function EntryRow({ row, categories, onChange }: { row: Row; categories: CategoryRead[]; onChange: (patch: Partial<Row>) => void }) {
  const { entry, candidates } = row;
  const missing = entry.lat === null && candidates?.length === 0;
  return (
    <li className={`flex gap-3 p-4 ${row.include ? '' : 'text-muted'}`}>
      <input type="checkbox" aria-label={`Import ${entry.name}`} checked={row.include} disabled={missing} className="mt-0.5 h-6 w-6 shrink-0 accent-accent" onChange={(event) => onChange({ include: event.target.checked })} />
      <div className="min-w-0 flex-1">
        <p className="break-words font-sign text-xl font-bold leading-tight">{entry.name}</p>
        {entry.address && <p className="text-[0.95rem] text-muted">{entry.address}</p>}
        {entry.stars && (
          <p className="mt-1 flex items-center gap-2 text-muted">
            <Stars value={entry.stars} />
            {formatDay(entry.visited_on)}
          </p>
        )}
        {entry.notes && <p className="mt-1 line-clamp-2 break-words">{entry.notes}</p>}
        {entry.existing_place && <p className="mt-1 text-warn">Already in your places as {entry.existing_place}</p>}
        {entry.similar_place && <p className="mt-1 text-warn">Similar to {entry.similar_place}, which is close by. Tick it to add it as a new place.</p>}
        {row.failed && <p className="mt-1 text-warn">Not looked up yet.</p>}
        {missing && <p className="mt-1 text-warn">No address found. Add this place by hand.</p>}
        {candidates && candidates.length > 0 && (
          <select aria-label={`Address of ${entry.name}`} value={row.choice} className="field mt-2" onChange={(event) => onChange({ choice: Number(event.target.value) })}>
            {candidates.map((candidate, index) => (
              <option key={index} value={index}>
                {[candidate.kind ? `${candidate.name} (${candidate.kind})` : candidate.name, candidate.address].filter(Boolean).join(', ')}
              </option>
            ))}
          </select>
        )}
        {row.include && (
          <div className="mt-2 flex flex-wrap gap-2">
            <select aria-label={`Category of ${entry.name}`} value={row.categoryId} className="chip" onChange={(event) => onChange({ categoryId: event.target.value })}>
              {categories.map(({ id, name }) => (
                <option key={id} value={id}>
                  {name}
                </option>
              ))}
            </select>
            {!entry.stars && (
              <button type="button" className="chip" aria-pressed={row.visited} onClick={() => onChange({ visited: !row.visited })}>
                Been there
              </button>
            )}
          </div>
        )}
      </div>
    </li>
  );
}
