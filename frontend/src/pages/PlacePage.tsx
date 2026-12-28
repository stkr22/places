import { useState } from 'react';
import { useMutation, useSuspenseQuery } from '@tanstack/react-query';
import { Link, useLocation, useParams } from 'react-router';
import {
  AlertTriangle, ArrowLeft, CalendarPlus, ChevronDown, CircleHelp, Clock, ExternalLink, Flag, Globe, Layers, MessageSquareText, Navigation, Pencil, Phone, Plus, Share2,
  ThumbsDown, ThumbsUp, Ticket, X,
} from 'lucide-react';

import { requestRefresh, setInCollection } from '../api/mutations';
import { placeQuery } from '../api/queries';
import type { HoursVersion, PlaceRead, VisitRead } from '../api/types';
import { CollectionDialog } from '../components/CollectionDialog';
import { Origin, Week } from '../components/HoursWeek';
import { useGoBack } from '../components/PanelHeader';
import { closureText } from '../lib/closure';
import { PhotoOrderDialog } from '../components/PhotoOrderDialog';
import { FailedUploads, Lightbox, PhotoButtons, PhotoStrip, useUpload } from '../components/Photos';
import type { FailedUpload } from '../components/Photos';
import { ReviewDialog } from '../components/ReviewDialog';
import { SharePlaceDialog } from '../components/ShareDialog';
import { useToast } from '../components/Toast';
import { CategoryPlate, RatingPlate } from '../components/ui/Plate';
import { PriceLevel } from '../components/ui/Price';
import { Stars } from '../components/ui/Stars';
import { formatDay, plural } from '../lib/format';
import { formatRanges, hasHours, weekdayIn } from '../lib/hours';
import { imageUrl } from '../lib/images';
import { formatMoney } from '../lib/money';
import { useTitle } from '../lib/useTitle';
import { useUnsaved } from '../lib/useUnsaved';

export function PlacePage() {
  const { id = '' } = useParams();
  const { data: place } = useSuspenseQuery(placeQuery(id));
  useTitle(place.name);
  const { search, state } = useLocation();
  const goBack = useGoBack('/');
  const [photoId, setPhotoId] = useState<string>();
  const [dialog, setDialog] = useState<'share' | 'collections' | 'review' | 'photos' | undefined>((state as { review?: boolean } | null)?.review && place.review.length > 0 ? 'review' : undefined);
  const upload = useUpload(place.id);
  const [failed, setFailed] = useState<FailedUpload[]>([]);
  const { question } = useUnsaved(upload.isPending || failed.length > 0, { saving: upload.isPending, text: 'Photos that couldn’t be uploaded will be lost.' });
  const sendPhotos = (files: File[], keep: FailedUpload[]) => upload.mutate(files, { onSuccess: (missing) => setFailed([...keep, ...missing]) });
  const tags = [...place.tags, ...place.provider_tags];
  const needsReview = place.review.length > 0;
  const cover = place.photos[0];
  const closure = closureText(place);

  return (
    <article className="flex min-h-full flex-col">
      {question}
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
          <div className="flex gap-2">
            <button
              type="button"
              aria-label={needsReview ? 'Needs a look' : 'Something wrong?'}
              title={needsReview ? 'Needs a look' : 'Something wrong?'}
              className={`btn-float ${needsReview ? 'text-warn' : ''}`}
              onClick={() => setDialog('review')}
            >
              {needsReview ? <CircleHelp className="h-5 w-5" /> : <Flag className="h-5 w-5" />}
            </button>
            <Link to={{ pathname: `/places/${place.id}/edit`, search }} aria-label="Edit place" className="btn-float">
              <Pencil className="h-5 w-5" />
            </Link>
          </div>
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
            {place.price_level && <PriceLevel level={place.price_level} className="ml-2" />}
          </p>
          {place.address && <p className="mt-2 text-muted">{place.address}</p>}
          <RatingSummary place={place} />
          {closure && (
            <p role="status" className="mt-3 flex items-center gap-2 font-semibold text-danger">
              <AlertTriangle className="h-5 w-5 shrink-0" />
              {closure}
            </p>
          )}
          {place.closed_permanently && place.closed !== 'for_good' && (
            <p role="status" className="mt-3 flex items-center gap-2 font-semibold text-danger">
              <AlertTriangle className="h-5 w-5 shrink-0" />
              OpenStreetMap lists it as closed for good
            </p>
          )}
          {tags.length > 0 && <TagLinks key={place.id} tags={tags} />}
        </header>

        {place.notes && <p className="whitespace-pre-wrap break-words border-l-4 border-plate pl-4 text-lg leading-snug">{place.notes}</p>}

        {place.description && (
          <section aria-label="Description">
            <p className="whitespace-pre-wrap break-words">{place.description.text}</p>
            {place.description.author && (
              <p className="mt-1 text-[0.95rem] text-muted">
                From{' '}
                {place.description.url ? (
                  <a href={place.description.url} target="_blank" rel="noreferrer" className="underline underline-offset-4">
                    {place.description.author}
                  </a>
                ) : (
                  place.description.author
                )}
              </p>
            )}
          </section>
        )}

        <Practical place={place} />

        <PlaceCollections place={place} onMore={() => setDialog('collections')} />

        <section>
          <h2 className="section-title mb-2">Open in</h2>
          <div className="grid grid-cols-2 gap-2">
            <MapLink href={place.links.google} label="Google Maps" />
            <MapLink href={place.links.apple} label="Apple Maps" />
            <DirectionsLink href={place.links.google_directions} app="Google Maps" />
            <DirectionsLink href={place.links.apple_directions} app="Apple Maps" />
          </div>
        </section>

        <section>
          <div className="mb-2 flex min-h-11 items-center justify-between gap-2">
            <h2 className="section-title">Photos</h2>
            {place.photos.length > 1 && (
              <button type="button" className="btn-secondary" onClick={() => setDialog('photos')}>
                Arrange
              </button>
            )}
          </div>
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
          {place.visit_count === 0 && <p className="text-muted">You find it under “Explore” until you log a visit.</p>}
          <ol className="divide-y divide-line">
            {place.visits.map((visit) => (
              <Visit key={visit.id} place={place} visit={visit} onPhoto={setPhotoId} />
            ))}
          </ol>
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

      {photoId && <Lightbox placeId={place.id} photos={place.photos} startId={photoId} onClose={() => setPhotoId(undefined)} />}
      {dialog === 'photos' && <PhotoOrderDialog placeId={place.id} photos={place.photos} onClose={() => setDialog(undefined)} />}
      {dialog === 'share' && <SharePlaceDialog place={place} onClose={() => setDialog(undefined)} />}
      {dialog === 'review' && <ReviewDialog place={place} onClose={() => setDialog(undefined)} />}
      {dialog === 'collections' && <CollectionDialog place={place} onClose={() => setDialog(undefined)} />}
    </article>
  );
}

const TAGS_SHOWN = 6;

/** Some places have more than a dozen, which would push the opening hours off the screen. */
function TagLinks({ tags }: { tags: string[] }) {
  const [all, setAll] = useState(tags.length <= TAGS_SHOWN + 1);
  return (
    <ul aria-label="Tags" className="mt-3 flex flex-wrap gap-1.5">
      {(all ? tags : tags.slice(0, TAGS_SHOWN)).map((tag) => (
        <li key={tag}>
          <Link to={{ pathname: '/', search: new URLSearchParams({ tag }).toString() }} className="inline-flex min-h-8 items-center rounded-full bg-accent-soft px-3 text-[0.95rem]">
            {tag}
          </Link>
        </li>
      ))}
      {!all && (
        <li>
          <button type="button" aria-label="Show all tags" className="inline-flex min-h-8 items-center rounded-full border border-line px-3 text-[0.95rem] text-muted" onClick={() => setAll(true)}>
            {tags.length - TAGS_SHOWN} more
          </button>
        </li>
      )}
    </ul>
  );
}

/** One tap adds or removes; the dialog is only needed for collections that aren't suggested. */
function PlaceCollections({ place, onMore }: { place: PlaceRead; onMore: () => void }) {
  const { notify } = useToast();
  const change = useMutation({
    mutationFn: ({ id, member }: { id: string; name: string; member: boolean }) => setInCollection(id, place.id, member),
    onSuccess: (_, { name, member }) => notify(member ? `Added to ${name}` : `Removed from ${name}`),
  });
  return (
    <section>
      <h2 className="section-title mb-2">Collections</h2>
      <ul className="flex flex-wrap gap-2">
        {place.collections.map(({ id, name }) => (
          <li key={id} className="inline-flex min-h-11 items-center rounded-full bg-accent-soft pl-4">
            <Link to={`/collections/${id}`} className="font-medium">
              {name}
            </Link>
            <button type="button" aria-label={`Remove from ${name}`} className="flex h-11 w-11 items-center justify-center" disabled={change.isPending} onClick={() => change.mutate({ id, name, member: false })}>
              <X className="h-4 w-4" />
            </button>
          </li>
        ))}
        {place.suggested_collections.map(({ id, name }) => (
          <li key={id}>
            <button type="button" aria-label={`Add to ${name}`} className="chip border-dashed" disabled={change.isPending} onClick={() => change.mutate({ id, name, member: true })}>
              <Plus className="h-4 w-4" />
              {name}
            </button>
          </li>
        ))}
        <li>
          <button type="button" className="chip" onClick={onMore}>
            <Layers className="h-4 w-4" />
            Add to a collection
          </button>
        </li>
      </ul>
    </section>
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

function DirectionsLink({ href, app }: { href: string; app: string }) {
  return (
    <a href={href} target="_blank" rel="noreferrer" aria-label={`Directions in ${app}`} className="btn-secondary">
      Directions
      <Navigation className="h-4 w-4 text-muted" />
    </a>
  );
}

function Practical({ place }: { place: PlaceRead }) {
  const { website_in_use: website, phone_in_use: phone, reviews_url: reviews, reservation_url: reservationUrl, reservation_hint: reservationHint } = place;
  const hours = place.hours_in_use;
  if (!website && !phone && !reviews && !reservationUrl && !reservationHint && !hours && !place.opening_hours_note) return null;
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
      {reviews && (
        <a href={reviews} target="_blank" rel="noreferrer" className={row}>
          <MessageSquareText className="h-5 w-5 shrink-0 text-muted" />
          <span className="truncate">Reviews on {new URL(reviews).hostname.replace(/^www\./, '')}</span>
        </a>
      )}
    </section>
  );
}

function Hours({ place }: { place: PlaceRead }) {
  const today = weekdayIn(place.timezone);
  const used = place.hours_in_use;
  const week = used?.week ?? null;
  if (!hasHours(week)) {
    return (
      <div className="flex min-h-11 items-center gap-3">
        <Clock className="h-5 w-5 shrink-0 text-muted" />
        <div className="min-w-0">
          {used?.text && <p className="break-words">{used.text}</p>}
          {place.opening_hours_note && <p>{place.opening_hours_note}</p>}
          {used && <HoursOrigin place={place} />}
        </div>
      </div>
    );
  }
  return (
    <details className="group">
      <summary className="flex min-h-11 list-none items-center gap-3 [&::-webkit-details-marker]:hidden">
        <Clock className="h-5 w-5 shrink-0 text-muted" />
        <span>
          <span className={`font-semibold ${place.open_now ? 'text-good' : 'text-danger'}`}>{place.open_now ? 'Open now' : 'Closed now'}</span>
          <span className="ml-2 text-muted">{formatRanges(week[today]) || 'Closed today'}</span>
          {used?.disputed && <span className="block text-[0.95rem] font-medium text-warn">Sources disagree, better check</span>}
        </span>
        <ChevronDown className="ml-auto h-5 w-5 text-muted transition-transform group-open:rotate-180" />
      </summary>
      <div className="pb-2 pl-8 pt-1">
        <Week week={week} today={today} />
        {place.opening_hours_note && <p className="mt-2 text-muted">{place.opening_hours_note}</p>}
        <HoursOrigin place={place} />
        {used?.disputed && used.others.map((version) => <OtherHours key={version.source} version={version} today={today} />)}
      </div>
    </details>
  );
}

function OtherHours({ version, today }: { version: HoursVersion; today: string }) {
  return (
    <section className="mt-3">
      <h3 className="mb-1 font-semibold">
        <Origin version={version} />
      </h3>
      {hasHours(version.week) ? <Week week={version.week} today={today} /> : <p>{version.text}</p>}
    </section>
  );
}

/** Where the hours come from and how old they are. */
function HoursOrigin({ place }: { place: PlaceRead }) {
  const { notify } = useToast();
  const refresh = useMutation({
    mutationFn: () => requestRefresh(place.id),
    onSuccess: () => notify('Marked. New hours arrive within some minutes.'),
  });
  // Typed by hand at an unknown time: nothing to tell.
  if (!place.hours_in_use || (place.hours_in_use.source === 'manual' && !place.hours_in_use.as_of)) return null;
  return (
    <p className="mt-1 flex flex-wrap items-center gap-x-4 text-[0.95rem] text-muted">
      <span>
        <Origin version={place.hours_in_use} />
      </span>
      {/* The worker only asks OpenStreetMap; nothing refreshes what was copied from elsewhere. */}
      {place.hours_in_use.source === 'osm' && (
        <button type="button" className="min-h-11 underline underline-offset-4" disabled={refresh.isPending} onClick={() => refresh.mutate()}>
          Check again
        </button>
      )}
    </p>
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
      {visit.spent !== null && <p className="text-muted">Spent {formatMoney(visit.spent, visit.currency)}</p>}
      {visit.companions.length > 0 && <p className="text-muted">With {visit.companions.join(', ')}</p>}
      {photos.length > 0 && <PhotoStrip photos={photos} onOpen={onPhoto} className="h-20" />}
    </li>
  );
}
