import { Star } from 'lucide-react';

const STARS = [1, 2, 3, 4, 5];

export function Stars({ value }: { value: number }) {
  return (
    <span role="img" aria-label={`${value} out of 5 stars`} className="inline-flex gap-0.5 align-[-2px]">
      {STARS.map((star) => (
        <Star key={star} className={`h-4 w-4 ${star <= value ? 'fill-sun text-sun' : 'text-line-strong'}`} />
      ))}
    </span>
  );
}

const WORDS = ['', 'Bad', 'Not great', 'Okay', 'Good', 'Excellent'];

/** Tapping the chosen star again removes the rating, since a visit doesn't need one. */
export function StarsInput({ value, onChange }: { value: number | null; onChange: (value: number | null) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-x-3">
      <div role="group" aria-label="Your rating" className="-ml-1.5 flex">
        {STARS.map((star) => (
          <button
            key={star}
            type="button"
            aria-label={`${star} ${star === 1 ? 'star' : 'stars'}`}
            aria-pressed={star === value}
            className="flex h-13 w-13 items-center justify-center rounded-lg transition-transform active:scale-90 motion-reduce:transition-none"
            onClick={() => onChange(star === value ? null : star)}
          >
            <Star className={`h-9 w-9 ${value !== null && star <= value ? 'fill-sun text-sun' : 'text-line-strong'}`} strokeWidth={1.6} />
          </button>
        ))}
      </div>
      <span className="text-muted">{value === null ? 'No rating' : WORDS[value]}</span>
    </div>
  );
}
