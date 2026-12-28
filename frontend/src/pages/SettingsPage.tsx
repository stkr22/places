import { useState } from 'react';
import { useMutation, useQuery, useSuspenseQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { Copy, Download, KeyRound, LogOut, MonitorSmartphone, Pencil, Plus, RefreshCw, Trash2, Upload, Waypoints } from 'lucide-react';

import { logoutUrl } from '../api/client';
import { useMe } from '../api/hooks/useProfile';
import { createToken, deleteCategory, reloadAreas, revokeSession, saveCategory } from '../api/mutations';
import { areasQuery, authSessionsQuery, categoriesQuery, reviewQuery } from '../api/queries';
import type { AuthSessionRead, CategoryRead } from '../api/types';
import { useToast } from '../components/Toast';
import { DeleteButton, Dialog } from '../components/ui/Dialog';
import { Field } from '../components/ui/Field';
import { CategoryPlate } from '../components/ui/Plate';
import { formatDay, inSentence, plural, toIsoDay } from '../lib/format';
import { CATEGORY_ICONS } from '../lib/icons';
import { useTitle } from '../lib/useTitle';

const day = (timestamp: string) => formatDay(toIsoDay(new Date(timestamp)));

export function SettingsPage() {
  const { data: me } = useMe();
  useTitle('Settings');
  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="page-title">Settings</h1>
          <p className="text-muted">Signed in as {me?.display_name}</p>
        </div>
        <a
          href={logoutUrl()}
          className="btn-secondary"
          // Where someone looked last is nobody else's business on a shared computer.
          onClick={() => localStorage.removeItem('places.map-view')}
        >
          <LogOut className="h-5 w-5" />
          Sign out
        </a>
      </div>
      <Upkeep />
      <Categories />
      <Access />
      <section>
        <h2 className="section-title">Your data</h2>
        <p className="mb-3 mt-1 text-muted">The complete export holds everything except the photo files.</p>
        <div className="flex flex-wrap gap-2">
          <Link to="/import" className="btn-secondary">
            <Upload className="h-5 w-5" />
            Import from Google
          </Link>
          <a href="/api/v1/export/places.json" download className="btn-secondary">
            <Download className="h-5 w-5" />
            Export everything
          </a>
          <a href="/api/v1/export/places.geojson" download className="btn-secondary">
            <Download className="h-5 w-5" />
            Export for map programs
          </a>
        </div>
      </section>
    </div>
  );
}

function Upkeep() {
  const { notify } = useToast();
  const { data: review } = useQuery(reviewQuery);
  const { data: areas = [] } = useQuery(areasQuery);
  const open = review?.results.length;
  const reload = useMutation({ mutationFn: reloadAreas, onSuccess: () => notify('Borders reloaded') });
  const oldest = areas.map((area) => area.fetched_at).sort()[0];
  return (
    <section>
      <h2 className="section-title">Upkeep</h2>
      <p className="mb-3 mt-1 text-muted">Places you flagged, opening hours that differ elsewhere, and entries that OpenStreetMap has several of.</p>
      <Link to="/review" className="btn-secondary">
        <Waypoints className="h-5 w-5" />
        {open === undefined ? 'Places that need a look' : open > 0 ? `${plural(open, 'place needs', 'places need')} a look` : 'Nothing needs a look'}
      </Link>
      {oldest && (
        <div className="mt-6">
          <h3 className="font-medium">Borders</h3>
          <p className="mb-3 text-muted">
            {areas.map(({ full_name: name }) => name.split(',')[0]).join(', ')}. Loaded from OpenStreetMap{areas.length > 1 && ', the oldest'} {inSentence(day(oldest))}. They hardly ever change.
          </p>
          <button type="button" className="btn-secondary" disabled={reload.isPending} onClick={() => reload.mutate()}>
            <RefreshCw className={`h-5 w-5 ${reload.isPending ? 'animate-spin' : ''}`} />
            {reload.isPending ? 'Reloading' : 'Reload borders'}
          </button>
        </div>
      )}
    </section>
  );
}

function Categories() {
  const { data: categories } = useSuspenseQuery(categoriesQuery);
  const [editing, setEditing] = useState<CategoryRead | 'new'>();
  return (
    <section>
      <h2 className="section-title mb-3">Categories</h2>
      <ul className="card divide-y divide-line">
        {categories.map((category) => (
          <li key={category.id} className="flex items-center gap-3 py-2 pl-4 pr-2">
            <CategoryPlate category={category} />
            <span className="min-w-0 flex-1 break-words font-medium">{category.name}</span>
            <span className="text-muted">{plural(category.place_count, 'place')}</span>
            <button type="button" aria-label={`Edit ${category.name}`} className="btn-icon" onClick={() => setEditing(category)}>
              <Pencil className="h-4 w-4" />
            </button>
          </li>
        ))}
      </ul>
      <button type="button" className="btn-secondary mt-3" onClick={() => setEditing('new')}>
        <Plus className="h-5 w-5" />
        Add a category
      </button>
      {editing && <CategoryDialog category={editing === 'new' ? undefined : editing} onClose={() => setEditing(undefined)} />}
    </section>
  );
}

// White icons stay readable on all of these.
const COLORS = ['#c2492f', '#a8750a', '#8a5a2b', '#3a7d44', '#0f766e', '#2276a8', '#3b5fa8', '#6b4fb0', '#8b3a78', '#b83262', '#5b6b7f', '#2f3a4f'];

function CategoryDialog({ category, onClose }: { category?: CategoryRead; onClose: () => void }) {
  const [name, setName] = useState(category?.name ?? '');
  const [icon, setIcon] = useState(category?.icon ?? 'map-pin');
  const [color, setColor] = useState(category?.color ?? '#0f766e');
  const save = useMutation({ mutationFn: () => saveCategory(category?.id, { name: name.trim(), icon, color }), onSuccess: onClose });
  return (
    <Dialog
      title={category ? 'Edit category' : 'Add a category'}
      onClose={onClose}
      footer={
        <button type="button" className="btn-primary" disabled={!name.trim() || save.isPending} onClick={() => save.mutate()}>
          {category ? 'Save changes' : 'Add category'}
        </button>
      }
    >
      <div className="flex flex-col gap-6">
        <div className="flex items-end gap-3">
          <CategoryPlate category={{ icon, color }} size="lg" />
          <div className="flex-1">
            <Field label="Name">{(props) => <input {...props} value={name} maxLength={200} className="field" onChange={(event) => setName(event.target.value)} />}</Field>
          </div>
        </div>
        <fieldset>
          <legend className="mb-2 font-medium">Colour</legend>
          <div className="grid grid-cols-6 gap-2">
            {COLORS.map((value) => (
              <button
                key={value}
                type="button"
                aria-label={`Colour ${value}`}
                aria-pressed={value === color}
                className="h-11 rounded-lg outline-offset-2 aria-pressed:outline-3 aria-pressed:outline-ink"
                style={{ background: value }}
                onClick={() => setColor(value)}
              />
            ))}
          </div>
        </fieldset>
        <fieldset>
          <legend className="mb-2 font-medium">Icon</legend>
          <div className="grid grid-cols-6 gap-1">
            {Object.entries(CATEGORY_ICONS).map(([value, Icon]) => (
              <button
                key={value}
                type="button"
                aria-label={value.replaceAll('-', ' ')}
                aria-pressed={value === icon}
                className="flex h-11 items-center justify-center rounded-lg hover:bg-sunken aria-pressed:bg-accent aria-pressed:text-on-accent"
                onClick={() => setIcon(value)}
              >
                <Icon className="h-5 w-5" />
              </button>
            ))}
          </div>
        </fieldset>
        {category && category.place_count === 0 && (
          <DeleteButton
            label="Delete category"
            question={`Delete ${category.name}?`}
            detail="No place uses it."
            onConfirm={async () => {
              await deleteCategory(category.id);
              onClose();
            }}
          />
        )}
        {category && category.place_count > 0 && <p className="text-muted">To delete this category, first move its places to another one.</p>}
      </div>
    </Dialog>
  );
}

function Access() {
  const { data: sessions = [] } = useQuery(authSessionsQuery);
  const { notify } = useToast();
  const [name, setName] = useState('');
  const [token, setToken] = useState<string>();
  const create = useMutation({
    mutationFn: (kind: 'api' | 'worker') => createToken(kind === 'worker' ? 'Worker' : name.trim(), kind),
    onSuccess: (value, kind) => {
      setToken(value);
      if (kind === 'api') setName('');
    },
  });
  const copy = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      notify('Copied');
    } catch {
      notify('Your browser didn’t allow copying. Select the text and copy it by hand.', 'error');
    }
  };
  const tokens = sessions.filter(({ kind }) => kind === 'api');
  const workers = sessions.filter(({ kind }) => kind === 'worker');
  const browsers = sessions.filter(({ kind }) => kind === 'browser');
  return (
    <>
      <section>
        <h2 className="section-title">Agent access</h2>
        <p className="mb-3 mt-1 text-muted">
          An agent reaches your places at <code className="rounded bg-sunken px-1.5 py-0.5 break-all">{window.location.origin}/mcp</code> with a token. It acts in
          your name. Tokens expire after 90 days.
        </p>
        {tokens.length > 0 && (
          <ul className="card mb-3 divide-y divide-line">
            {tokens.map((session) => (
              <Session key={session.id} session={session} />
            ))}
          </ul>
        )}
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            if (name.trim()) create.mutate('api');
          }}
        >
          <input aria-label="Name of the new token" placeholder="Claude on my laptop" maxLength={100} value={name} className="field" onChange={(event) => setName(event.target.value)} />
          <button type="submit" className="btn-secondary" disabled={!name.trim() || create.isPending}>
            Create token
          </button>
        </form>
        {token && (
          <Dialog
            title="Your new token"
            onClose={() => setToken(undefined)}
            footer={
              <button type="button" className="btn-primary" onClick={() => void copy(token)}>
                <Copy className="h-5 w-5" />
                Copy token
              </button>
            }
          >
            <p className="mb-3">Copy it now. It isn’t shown again.</p>
            <code data-testid="token" className="block break-all rounded-xl bg-canvas p-4 text-[0.95rem]">
              {token}
            </code>
          </Dialog>
        )}
      </section>
      <section>
        <h2 className="section-title">Hours from OpenStreetMap</h2>
        <p className="mb-3 mt-1 text-muted">A separate worker fills in opening hours, cuisine, website and phone. What you enter yourself always counts first.</p>
        {workers.length > 0 && (
          <ul className="card mb-3 divide-y divide-line">
            {workers.map((session) => (
              <Session key={session.id} session={session} />
            ))}
          </ul>
        )}
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-secondary" disabled={create.isPending} onClick={() => create.mutate('worker')}>
            <KeyRound className="h-5 w-5" />
            Create worker token
          </button>
        </div>
      </section>
      <section>
        <h2 className="section-title mb-3">Signed-in browsers</h2>
        <ul className="card divide-y divide-line">
          {browsers.map((session) => (
            <Session key={session.id} session={session} />
          ))}
        </ul>
      </section>
    </>
  );
}

function Session({ session }: { session: AuthSessionRead }) {
  const isToken = session.kind !== 'browser';
  const Icon = isToken ? KeyRound : MonitorSmartphone;
  const used = session.last_used_at ? `Last used: ${day(session.last_used_at)}` : 'Never used';
  return (
    <li className="flex items-center gap-3 py-2 pl-4 pr-2">
      <Icon className="h-5 w-5 shrink-0 text-muted" />
      <span className="min-w-0 flex-1">
        <span className="block break-words font-medium">{session.label}</span>
        <span className="block text-[0.95rem] text-muted">
          {session.current ? 'This browser' : used}
          {isToken && `, expires ${day(session.expires_at)}`}
        </span>
      </span>
      {!session.current && (
        <DeleteButton
          label={isToken ? 'Revoke' : 'Sign out'}
          question={isToken ? `Revoke ${session.label}?` : `Sign out ${session.label}?`}
          detail={isToken ? 'Whatever uses this token loses access at once.' : 'That browser has to sign in again.'}
          subject={session.label}
          iconOnly={<Trash2 className="h-5 w-5" />}
          onConfirm={() => revokeSession(session.id)}
        />
      )}
    </li>
  );
}
