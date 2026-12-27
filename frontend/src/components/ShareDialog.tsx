import { useState } from 'react';
import type { ReactNode } from 'react';
import { Copy, Share2 } from 'lucide-react';

import type { PlaceRead, PlaceSummary } from '../api/types';
import { collectionText, placeText, shareText } from '../lib/share';
import { useToast } from './Toast';
import { Dialog } from './ui/Dialog';

/** Shows exactly what is sent. If sharing and copying fail, the text can still be selected by hand. */
function ShareTextDialog({ title, name, text, onClose, children }: { title: string; name: string; text: string; onClose: () => void; children?: ReactNode }) {
  const { notify } = useToast();
  const canShare = typeof navigator.share === 'function' && window.matchMedia('(pointer: coarse)').matches;
  const send = async () => {
    try {
      const outcome = await shareText(name, text);
      if (outcome === 'copied') notify('Copied. Paste it into a message.');
      if (outcome !== 'cancelled') onClose();
    } catch {
      notify('Your browser didn’t allow copying. Select the text and copy it by hand.', 'error');
    }
  };
  return (
    <Dialog
      title={title}
      onClose={onClose}
      footer={
        <button type="button" className="btn-primary" onClick={() => void send()}>
          {canShare ? <Share2 className="h-5 w-5" /> : <Copy className="h-5 w-5" />}
          {canShare ? 'Share' : 'Copy'}
        </button>
      }
    >
      <p className="mb-3 text-muted">Your friends get this text. They need neither this app nor an account.</p>
      <pre data-testid="share-text" className="whitespace-pre-wrap break-words rounded-xl bg-canvas p-4 font-sans select-text">
        {text}
      </pre>
      {children}
      <p className="mt-2 text-[0.95rem] text-muted">Ratings, visits and photos are never shared.</p>
    </Dialog>
  );
}

export function SharePlaceDialog({ place, onClose }: { place: PlaceRead; onClose: () => void }) {
  const [withNote, setWithNote] = useState(false);
  return (
    <ShareTextDialog title="Share this place" name={place.name} text={placeText(place, withNote ? place.notes : '')} onClose={onClose}>
      {place.notes && (
        <label className="mt-3 flex min-h-11 items-center gap-3">
          <input type="checkbox" className="h-5 w-5 accent-accent" checked={withNote} onChange={(event) => setWithNote(event.target.checked)} />
          Include my note
        </label>
      )}
    </ShareTextDialog>
  );
}

export function ShareCollectionDialog({ name, places, onClose }: { name: string; places: PlaceSummary[]; onClose: () => void }) {
  return <ShareTextDialog title="Share this collection" name={name} text={collectionText(name, places)} onClose={onClose} />;
}
