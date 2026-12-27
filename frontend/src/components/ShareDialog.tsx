import { useState } from 'react';
import { Copy, Share2 } from 'lucide-react';

import type { PlaceRead } from '../api/types';
import { placeText, shareText } from '../lib/share';
import { useToast } from './Toast';
import { Dialog } from './ui/Dialog';

export function useShare() {
  const { notify } = useToast();
  return async (title: string, text: string) => {
    try {
      if ((await shareText(title, text)) === 'copied') notify('Copied. Paste it into a message.');
    } catch {
      notify('Your browser didn’t allow copying. Select the text and copy it by hand.', 'error');
    }
  };
}

export function ShareDialog({ place, onClose }: { place: PlaceRead; onClose: () => void }) {
  const [withNote, setWithNote] = useState(false);
  const share = useShare();
  const canShare = typeof navigator.share === 'function' && window.matchMedia('(pointer: coarse)').matches;
  const text = placeText(place, withNote ? place.notes : '');
  return (
    <Dialog
      title="Share this place"
      onClose={onClose}
      footer={
        <button type="button" className="btn-primary" onClick={() => void share(place.name, text).then(onClose)}>
          {canShare ? <Share2 className="h-5 w-5" /> : <Copy className="h-5 w-5" />}
          {canShare ? 'Share' : 'Copy'}
        </button>
      }
    >
      <p className="mb-3 text-muted">Your friends get this text. They need neither this app nor an account.</p>
      <pre data-testid="share-text" className="whitespace-pre-wrap break-words rounded-xl bg-canvas p-4 font-sans">
        {text}
      </pre>
      {place.notes && (
        <label className="mt-3 flex min-h-11 items-center gap-3">
          <input type="checkbox" className="h-5 w-5 accent-accent" checked={withNote} onChange={(event) => setWithNote(event.target.checked)} />
          Include my note
        </label>
      )}
      <p className="mt-2 text-[0.95rem] text-muted">Ratings, visits and photos are never shared.</p>
    </Dialog>
  );
}
