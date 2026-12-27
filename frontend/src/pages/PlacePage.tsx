import { useState } from 'react';
import { useSuspenseQuery } from '@tanstack/react-query';
import { Link, useLocation, useParams } from 'react-router';
import {
  ArrowLeft, CalendarPlus, ChevronDown, Clock, ExternalLink, Globe, Layers, Navigation, Pencil, Phone, Share2,
  ThumbsDown, ThumbsUp, Ticket,
} from 'lucide-react';

import { placeQuery } from '../api/queries';
import type { PlaceRead, VisitRead } from '../api/types';
import { CollectionDialog } from '../components/CollectionDialog';
import { useGoBack } from '../components/PanelHeader';
import { FailedUploads, Lightbox, PhotoButtons, PhotoStrip, useUpload } from '../components/Photos';
import type { FailedUpload } from '../components/Photos';
import { SharePlaceDialog } from '../components/ShareDialog';
import { CategoryPlate, RatingPlate } from '../components/ui/Plate';
import { Stars } from '../components/ui/Stars';
import { formatDay, plural } from '../lib/format';
import { formatRanges, hasHours, WEEKDAY_LABELS, weekdayIn, WEEKDAYS } from '../lib/hours';
import { imageUrl } from '../lib/images';

export function PlacePage() {
  const { id = '' } = useParams();
  const { data: place } = useSuspenseQuery(placeQuery(id));
  const { search } = useLocation();
  const goBack = useGoBack('/');
  const [photoId, setPhotoId] = useState<string>();
  const [dialog, setDialog] = useState<'share' | 'collections'>();
  const upload = useUpload(place.id);
  const [failed, setFailed] = useState<FailedUpload[]>([]);
  const sendPhotos = (files: File[], keep: FailedUpload[]) => upload.mutate(files, { onSuccess: (missing) => setFailed([...keep, ...missing]) });
  const cover = place.photos.find((photo) => photo.is_cover);

  return (
    <article className="flex min-h-full flex-col">
      <div className={`relative ${cover ? '' : 'h-16'}`}>
        {cover && (
          <button type="button" aria-label="Open the cover photo" className="block w-full" onClick={() => setPhotoId(cover.id)}>
            <img src={imageUrl(cover.id)} alt="" className="aspect-[16/11] w-full bg-sunken object-cover" />
          </button>
        )}
        <div className="absolute inset-x-3 top-[max(0.75rem,env(safe-area-inset-top))] flex justify-between">
          <button type="button" aria-label="Back" className="btn-float" onClick={goBack}>
            <ArrowLeft className="h-5 w-5" />
          </button>
          <Link to={{ pathname: `/places/${place.id}/edit`, search }} aria-label="Edit place" className="btn-float">
            <Pencil className="h-5 w-5" />
          </Link>
        </div>
      </div>

      <div className="flex flex-1 flex-col gap-7 px-5 pb-8 pt-4">
        <header>
          <div className="flex items-start justify-between gap-4">
            <h1 className={`page-title min-w-0 text-balance break-words ${place.name.length > 32 ? 'text-3xl' : ''}`}>{place.name}</h1>
            <RatingPlate average={place.rating_average} visited={place.visit_count > 0} size="lg" />
          </div>
          <p className="mt-2 flex items-center gap-2">
            <CategoryPlate category={place.category} size="sm" />
            {place.category.name}
          </p>
          {place.address && <p className="mt-2 text-muted">{place.address}</p>}
          <RatingSummary place={place} />
          {place.tags.length > 0 && (
            <ul aria-label="Tags" className="mt-3 flex flex-wrap gap-1.5">
              {place.tags.map((tag) => (
                <li key={tag}>
                  <Link to={{ pathname: '/', search: new URLSearchParams({ tag }).toString() }} className="inline-flex min-h-8 items-center rounded-full bg-accent-soft px-3 text-[0.95rem]">
                    {tag}
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </header>

        {place.notes && <p className="whitespace-pre-wrap break-words border-l-4 border-plate pl-4 text-lg leading-snug">{place.notes}</p>}

        <Practical place={place} />

        <section>
          <h2 className="section-title mb-2">Open in</h2>
          <div className="grid grid-cols-2 gap-2">
            <MapLink href={place.links.google} label="Google Maps" />
            <MapLink href={place.links.apple} label="Apple Maps" />
          </div>
          <a href={place.links.apple_directions} target="_blank" rel="noreferrer" className="mt-1 inline-flex min-h-11 items-center underline underline-offset-4">
            Directions in Apple Maps
          </a>
        </section>

        <section>
          <h2 className="section-title mb-2">Photos</h2>
          {place.photos.length > 0 && (
            <div className="-mx-5 mb-3 pl-5">
              <PhotoStrip photos={place.photos} onOpen={setPhotoId} />
            </div>
          )}
          <FailedUploads failed={failed} busy={upload.isPending} onRetry={(files) => sendPhotos(files, [])} onDiscard={() => setFailed([])} />
          <PhotoButtons busy={upload.isPending} onFiles={(files) => files.length > 0 && sendPhotos(files, failed)} />
        </section>

        <section>
          <h2 className="section-title mb-1">{place.visit_count > 0 ? plural(place.visit_count, 'visit') : 'No visits yet'}</h2>
          {place.visit_count === 0 && <p className="text-muted">This place is on your wishlist until you log a visit.</p>}
          <ol className="divide-y divide-line">
            {place.visits.map((visit) => (
              <Visit key={visit.id} place={place} visit={visit} onPhoto={setPhotoId} />
            ))}
          </ol>
        </section>

        <section>
          <h2 className="section-title mb-2">Collections</h2>
          <button type="button" className="btn-secondary w-full justify-start" onClick={() => setDialog('collections')}>
            <Layers className="h-5 w-5 text-muted" />
            {place.collections.length > 0 ? place.collections.map(({ name }) => name).join(', ') : 'Add to a collection'}
          </button>
        </section>
      </div>

      {/* The three things people come here for, within thumb reach. */}
      <div className="sticky bottom-0 z-10 grid grid-cols-[1fr_1fr_auto] gap-2 border-t border-line bg-surface px-3 py-2.5">
        <a href={place.links.google_directions} target="_blank" rel="noreferrer" className="btn-primary">
          <Navigation className="h-5 w-5" />
          Navigate
        </a>
        <Link to={{ pathname: `/places/${place.id}/visits/new`, search }} className="btn-secondary">
          <CalendarPlus className="h-5 w-5" />
          Log visit
        </Link>
        <button type="button" aria-label="Share" className="btn-secondary px-3" onClick={() => setDialog('share')}>
          <Share2 className="h-5 w-5" />
        </button>
      </div>

      {photoId && <Lightbox photos={place.photos} startId={photoId} onClose={() => setPhotoId(undefined)} />}
      {dialog === 'share' && <SharePlaceDialog place={place} onClose={() => setDialog(undefined)} />}
      {dialog === 'collections' && <CollectionDialog place={place} onClose={() => setDialog(undefined)} />}
    </article>
  );
}

function RatingSummary({ place }: { place: PlaceRead }) {
  if (place.rating_average === null) return null;
  // With a single rating, average, last and own are all the same number.
  const showLast = place.rating_count > 1 && place.rating_last !== null;
  return (
    <p className="mt-2 text-muted">
      Average of {plural(place.rating_count, 'rating')}
      {showLast && `, last time ${place.rating_last?.toFixed(1)}`}
    </p>
  );
}

function MapLink({ href, label }: { href: string; label: string }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" className="btn-secondary">
      {label}
      <ExternalLink className="h-4 w-4 text-muted" />
    </a>
  );
}

function Practical({ place }: { place: PlaceRead }) {
  const { website, phone, reservation_url: reservationUrl, reservation_hint: reservationHint } = place;
  const hours = hasHours(place.opening_hours);
  if (!website && !phone && !reservationUrl && !reservationHint && !hours && !place.opening_hours_note) return null;
  const row = 'flex min-h-11 items-center gap-3';
  return (
    <section aria-label="Practical information" className="flex flex-col">
      {(hours || place.opening_hours_note) && <Hours place={place} />}
      {(reservationUrl || reservationHint) && (
        <div className={row}>
          <Ticket className="h-5 w-5 shrink-0 text-muted" />
          <span className="min-w-0 break-words">
            {reservationUrl ? (
              <a href={reservationUrl} target="_blank" rel="noreferrer" className="font-medium text-accent underline underline-offset-4">
                Reserve
              </a>
            ) : (
              'Reservation'
            )}
            {reservationHint && <span className={reservationUrl ? 'ml-2 text-muted' : ''}>{reservationUrl ? reservationHint : `: ${reservationHint}`}</span>}
          </span>
        </div>
      )}
      {phone && (
        <a href={`tel:${phone.replace(/[^\d+]/g, '')}`} className={row}>
          <Phone className="h-5 w-5 shrink-0 text-muted" />
          {phone}
        </a>
      )}
      {website && (
        <a href={website} target="_blank" rel="noreferrer" className={row}>
          <Globe className="h-5 w-5 shrink-0 text-muted" />
          <span className="truncate">{website.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '')}</span>
        </a>
      )}
    </section>
  );
}

function Hours({ place }: { place: PlaceRead }) {
  const today = weekdayIn(place.timezone);
  const hours = place.opening_hours;
  if (!hasHours(hours)) {
    return (
      <p className="flex min-h-11 items-center gap-3">
        <Clock className="h-5 w-5 shrink-0 text-muted" />
        {place.opening_hours_note}
      </p>
    );
  }
  return (
    <details className="group">
      <summary className="flex min-h-11 list-none items-center gap-3 [&::-webkit-details-marker]:hidden">
        <Clock className="h-5 w-5 shrink-0 text-muted" />
        <span>
          <span className={`font-semibold ${place.open_now ? 'text-good' : 'text-danger'}`}>{place.open_now ? 'Open now' : 'Closed now'}</span>
          <span className="ml-2 text-muted">{formatRanges(hours[today]) || 'Closed today'}</span>
        </span>
        <ChevronDown className="ml-auto h-5 w-5 text-muted transition-transform group-open:rotate-180" />
      </summary>
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 pb-2 pl-8">
        {WEEKDAYS.map((day) => (
          <div key={day} className={`contents ${day === today ? 'font-semibold' : ''}`}>
            <dt>{WEEKDAY_LABELS[day]}</dt>
            <dd className="tabular-nums">{formatRanges(hours[day]) || 'Closed'}</dd>
          </div>
        ))}
      </dl>
      {place.opening_hours_note && <p className="pb-2 pl-8 text-muted">{place.opening_hours_note}</p>}
    </details>
  );
}

function Visit({ place, visit, onPhoto }: { place: PlaceRead; visit: VisitRead; onPhoto: (id: string) => void }) {
  const { search } = useLocation();
  const photos = place.photos.filter((photo) => visit.photo_ids.includes(photo.id));
  return (
    <li className="flex flex-col gap-2 py-4">
      <div className="flex items-center justify-between">
        <h3 className="font-sign text-xl font-bold">{formatDay(visit.visited_on)}</h3>
        <Link to={{ pathname: `/places/${place.id}/visits/${visit.id}`, search }} aria-label={`Edit visit: ${formatDay(visit.visited_on)}`} className="btn-icon -my-2 -mr-2">
          <Pencil className="h-4 w-4" />
        </Link>
      </div>
      {visit.ratings.length > 0 && (
        <ul className="flex flex-wrap gap-x-5 gap-y-1">
          {visit.ratings.map((rating) => (
            <li key={rating.user_id} className="flex items-center gap-2">
              {/* The name only matters once several people rate. */}
              {!(visit.ratings.length === 1 && rating.mine) && <span>{rating.mine ? 'You' : rating.user_name}</span>}
              <Stars value={rating.stars} />
            </li>
          ))}
        </ul>
      )}
      {visit.notes && <p className="whitespace-pre-wrap break-words">{visit.notes}</p>}
      {visit.dishes.length > 0 && (
        <ul className="flex flex-col gap-1">
          {visit.dishes.map((dish, index) => (
            <li key={index} className="flex gap-2">
              {dish.liked === true && <ThumbsUp aria-label="Liked" className="mt-1 h-4 w-4 shrink-0 text-good" />}
              {dish.liked === false && <ThumbsDown aria-label="Not liked" className="mt-1 h-4 w-4 shrink-0 text-danger" />}
              {dish.liked === null && <span className="mx-1 mt-2.5 h-2 w-2 shrink-0 rounded-full bg-line-strong" />}
              <span className="min-w-0 break-words">
                <span className="font-medium">{dish.name}</span>
                {dish.remark && <span className="text-muted">, {dish.remark}</span>}
              </span>
            </li>
          ))}
        </ul>
      )}
      {visit.companions.length > 0 && <p className="text-muted">With {visit.companions.join(', ')}</p>}
      {photos.length > 0 && <PhotoStrip photos={photos} onOpen={onPhoto} className="h-20" />}
    </li>
  );
}
