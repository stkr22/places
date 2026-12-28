import { useEffect, useRef, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { Camera, ChevronLeft, ChevronRight, ImagePlus, LoaderCircle, Trash2, X } from 'lucide-react';

import { ApiError } from '../api/client';
import { deletePhoto, orderPhotos, refreshPlaces, updatePhoto, uploadPhoto } from '../api/mutations';
import type { PhotoRead } from '../api/types';
import { plural } from '../lib/format';
import { imageUrl, shrink, thumbnailUrl } from '../lib/images';
import { useModal } from '../lib/openDialogs';
import { useMediaQuery } from '../lib/useMediaQuery';
import { useToast } from './Toast';
import { DeleteButton } from './ui/Dialog';

// Naming the types makes iPhones convert their HEIC photos.
const TYPES = 'image/jpeg,image/png,image/webp';

export function PhotoButtons({ onFiles, busy = false }: { onFiles: (files: File[]) => void; busy?: boolean }) {
  // Only touch devices have a camera app behind the "capture" attribute.
  const hasCamera = useMediaQuery('(pointer: coarse)');
  const pick = (input: HTMLInputElement) => {
    onFiles([...(input.files ?? [])]);
    input.value = '';
  };
  const style = `btn-secondary flex-1 focus-within:outline-2 focus-within:outline-accent ${busy ? 'pointer-events-none opacity-60' : 'cursor-pointer'}`;
  return (
    <div className="flex gap-2">
      {hasCamera && (
        <label className={style}>
          <Camera className="h-5 w-5" />
          Take photo
          <input type="file" accept="image/*" capture="environment" className="sr-only" disabled={busy} onChange={(event) => pick(event.target)} />
        </label>
      )}
      <label className={style}>
        {busy ? <LoaderCircle className="h-5 w-5 animate-spin" /> : <ImagePlus className="h-5 w-5" />}
        {busy ? 'Uploading' : 'Add photos'}
        <input type="file" accept={TYPES} multiple className="sr-only" disabled={busy} onChange={(event) => pick(event.target)} />
      </label>
    </div>
  );
}

export interface FailedUpload {
  file: File;
  /** The server didn't accept the file, so trying again is pointless. */
  refused: boolean;
}

/** Uploads one after another; returns the files that failed. */
export async function uploadAll(placeId: string, files: File[], visitId?: string): Promise<FailedUpload[]> {
  const failed: FailedUpload[] = [];
  for (const file of files) {
    try {
      await uploadPhoto(placeId, await shrink(file), visitId);
    } catch (error) {
      failed.push({ file, refused: error instanceof ApiError && (error.status === 400 || error.status === 413) });
    }
  }
  await refreshPlaces();
  return failed;
}

export function useUpload(placeId: string) {
  const notifyFailed = useNotifyFailed();
  return useMutation({ mutationFn: (files: File[]) => uploadAll(placeId, files), onSuccess: notifyFailed });
}

/** The page with the failed files may have been left meanwhile, and nobody would know that they are missing. */
export function useNotifyFailed(): (failed: FailedUpload[]) => void {
  const { notify } = useToast();
  return (failed) => {
    if (failed.length > 0) notify(`${plural(failed.length, 'photo')} couldn’t be uploaded`, 'error');
  };
}

/** Keeps failed files at hand: a picture just taken often exists nowhere else on the phone. */
export function FailedUploads({ failed, busy, onRetry, onDiscard }: { failed: FailedUpload[]; busy: boolean; onRetry: (files: File[]) => void; onDiscard: () => void }) {
  if (failed.length === 0) return null;
  const refused = failed.filter((entry) => entry.refused);
  const again = failed.filter((entry) => !entry.refused).map(({ file }) => file);
  return (
    <div role="alert" className="mb-3 rounded-xl bg-accent-soft p-4">
      {again.length > 0 && <p className="font-medium">{plural(again.length, 'photo')} couldn’t be uploaded. Check your connection.</p>}
      {refused.length > 0 && (
        <p className="font-medium break-words">
          Not accepted: {refused.map(({ file }) => file.name).join(', ')}. Use JPEG, PNG or WebP up to 20 MB.
        </p>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {again.length > 0 && (
          <button type="button" className="btn-primary" disabled={busy} onClick={() => onRetry(again)}>
            {busy ? 'Uploading' : 'Try again'}
          </button>
        )}
        <button type="button" className="btn-secondary" disabled={busy} onClick={onDiscard}>
          {again.length > 0 ? 'Discard' : 'OK'}
        </button>
      </div>
    </div>
  );
}

/** Previews of files that are uploaded only when the form is saved. */
export function PendingPhotos({ files, onRemove }: { files: File[]; onRemove: (file: File) => void }) {
  if (files.length === 0) return null;
  return (
    <ul className="mb-2 flex flex-wrap gap-2">
      {files.map((file) => (
        <li key={`${file.name}-${file.lastModified}-${file.size}`} className="relative">
          <Preview file={file} />
          <button
            type="button"
            aria-label={`Remove ${file.name}`}
            className="absolute -right-2.5 -top-2.5 flex h-10 w-10 items-center justify-center rounded-full bg-inverse text-on-inverse"
            onClick={() => onRemove(file)}
          >
            <X className="h-4 w-4" />
          </button>
        </li>
      ))}
    </ul>
  );
}

function Preview({ file }: { file: File }) {
  const [url, setUrl] = useState<string>();
  useEffect(() => {
    const next = URL.createObjectURL(file);
    setUrl(next);
    return () => URL.revokeObjectURL(next);
  }, [file]);
  return <img src={url} alt={file.name} className="h-20 w-20 rounded-lg bg-sunken object-cover" />;
}

export function PhotoStrip({ photos, onOpen, className = 'h-32' }: { photos: PhotoRead[]; onOpen: (id: string) => void; className?: string }) {
  return (
    <ul className="scrollbar-none flex snap-x gap-2 overflow-x-auto">
      {photos.map((photo) => (
        <li key={photo.id} className="shrink-0 snap-start">
          <button type="button" aria-label={photo.caption || 'Open photo'} className="block" onClick={() => onOpen(photo.id)}>
            <img
              src={thumbnailUrl(photo.id)}
              alt=""
              loading="lazy"
              className={`${className} rounded-lg bg-sunken object-cover`}
              style={{ aspectRatio: Math.min(Math.max(photo.width / photo.height, 0.75), 1.6) }}
            />
          </button>
        </li>
      ))}
    </ul>
  );
}

export function Lightbox({ placeId, photos, startId, onClose }: { placeId: string; photos: PhotoRead[]; startId: string; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const strip = useRef<HTMLUListElement>(null);
  const [index, setIndex] = useState(() => Math.max(photos.findIndex(({ id }) => id === startId), 0));
  const photo = photos[Math.min(index, photos.length - 1)];

  const cover = useMutation({ mutationFn: (id: string) => orderPhotos(placeId, [id]) });
  const coverId = photos[0]?.id;
  const knownCover = useRef(coverId);

  useModal(dialog);
  useEffect(() => {
    strip.current?.children[index]?.scrollIntoView({ behavior: 'instant', block: 'nearest', inline: 'start' });
    // Only on opening; afterwards the strip's own scrolling leads.
  }, []);

  useEffect(() => {
    if (knownCover.current === coverId) return;
    knownCover.current = coverId;
    // The photo shown has just moved to the front. Only now that it's there can the strip follow.
    strip.current?.scrollTo({ left: 0, behavior: 'instant' });
  }, [coverId]);

  if (!photo) return null;
  const step = (by: number) => strip.current?.children[index + by]?.scrollIntoView({ block: 'nearest', inline: 'start' });
  return (
    <dialog
      ref={dialog}
      aria-label="Photos"
      className="m-0 flex h-dvh max-h-none w-screen max-w-none flex-col bg-black p-0 text-white"
      onCancel={(event) => {
        // Both also hear what happens in the question before a photo is deleted.
        if (event.target !== event.currentTarget) return;
        event.preventDefault();
        // A caption is saved when its field loses the focus.
        if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
        onClose();
      }}
      onKeyDown={(event) => {
        if (event.target instanceof HTMLInputElement || (event.target as Element).closest('dialog') !== event.currentTarget) return;
        if (event.key === 'ArrowRight') step(1);
        if (event.key === 'ArrowLeft') step(-1);
      }}
    >
      <div className="flex items-center justify-between p-2 pt-[max(0.5rem,env(safe-area-inset-top))]">
        <button type="button" aria-label="Close" className="btn-icon text-white hover:bg-white/15 hover:text-white" onClick={onClose}>
          <X className="h-6 w-6" />
        </button>
        <span className="tabular-nums" aria-live="polite">
          {index + 1} of {photos.length}
        </span>
        <span className="text-ink">
          <span className="[&_.btn-icon]:text-white">
            <DeleteButton
              label="Delete photo"
              question="Delete this photo?"
              iconOnly={<Trash2 className="h-5 w-5" />}
              onConfirm={async () => {
                await deletePhoto(photo.id);
                if (photos.length <= 1) onClose();
                // The strip stays where it is and now shows the next photo, or the last one.
                else setIndex(Math.min(index, photos.length - 2));
              }}
            />
          </span>
        </span>
      </div>
      <div className="relative min-h-0 flex-1">
        <ul
          ref={strip}
          className="scrollbar-none flex h-full snap-x snap-mandatory overflow-x-auto scroll-smooth motion-reduce:scroll-auto"
          onScroll={(event) => {
            const { scrollLeft, clientWidth } = event.currentTarget;
            const next = Math.round(scrollLeft / Math.max(clientWidth, 1));
            if (next !== index) setIndex(next);
          }}
        >
          {photos.map(({ id, caption }) => (
            <li key={id} className="flex h-full w-full shrink-0 snap-start items-center justify-center">
              <img src={imageUrl(id)} alt={caption || 'Photo of the place'} loading="lazy" className="max-h-full max-w-full object-contain" />
            </li>
          ))}
        </ul>
        {index > 0 && <Arrow side="left" onClick={() => step(-1)} />}
        {index < photos.length - 1 && <Arrow side="right" onClick={() => step(1)} />}
      </div>
      <PhotoDetails key={photo.id} photo={photo} isCover={photo.id === coverId} busy={cover.isPending} onCover={() => cover.mutate(photo.id)} />
    </dialog>
  );
}

function Arrow({ side, onClick }: { side: 'left' | 'right'; onClick: () => void }) {
  const Icon = side === 'left' ? ChevronLeft : ChevronRight;
  return (
    <button
      type="button"
      aria-label={side === 'left' ? 'Previous photo' : 'Next photo'}
      className={`absolute top-1/2 hidden h-12 w-12 -translate-y-1/2 items-center justify-center rounded-full bg-black/50 md:flex ${side === 'left' ? 'left-4' : 'right-4'}`}
      onClick={onClick}
    >
      <Icon className="h-6 w-6" />
    </button>
  );
}

function PhotoDetails({ photo, isCover, busy, onCover }: { photo: PhotoRead; isCover: boolean; busy: boolean; onCover: () => void }) {
  const [caption, setCaption] = useState(photo.caption);
  const change = useMutation({ mutationFn: (input: { caption: string }) => updatePhoto(photo.id, input) });
  const save = () => {
    if (caption.trim() !== photo.caption) change.mutate({ caption: caption.trim() });
  };
  return (
    <div className="flex items-center gap-2 p-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] md:mx-auto md:w-full md:max-w-2xl">
      <input
        aria-label="Caption"
        placeholder="Add a caption"
        maxLength={500}
        value={caption}
        className="min-h-11 min-w-0 flex-1 rounded-lg bg-white/10 px-3 placeholder:text-white/60"
        onChange={(event) => setCaption(event.target.value)}
        onBlur={save}
        onKeyDown={(event) => {
          if (event.key === 'Enter') event.currentTarget.blur();
        }}
      />
      <button
        type="button"
        disabled={isCover || busy}
        className="min-h-11 rounded-lg bg-white/15 px-4 font-medium disabled:opacity-60"
        onClick={onCover}
      >
        {isCover ? 'Cover photo' : 'Use as cover'}
      </button>
    </div>
  );
}
