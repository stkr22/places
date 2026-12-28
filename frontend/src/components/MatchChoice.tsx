import { useMutation } from '@tanstack/react-query';

import { decideMatch } from '../api/mutations';
import type { UnclearMatch } from '../api/types';
import { formatDistance } from '../lib/format';

type Props = Pick<UnclearMatch, 'provider' | 'candidates'> & { placeId: string; onSettled?: () => void };

/** The entries at a provider that may be a place. One tap settles it. */
export function MatchChoice({ placeId, provider, candidates, onSettled }: Props) {
  const decide = useMutation({ mutationFn: (externalId: string | null) => decideMatch(placeId, provider, externalId) });
  return (
    <div className="flex flex-col gap-2">
      {candidates.map(({ external_id: id, name, detail, distance_m: metres }) => (
        <button key={id} type="button" className="btn-secondary h-auto w-full justify-between py-2 text-left" disabled={decide.isPending} onClick={() => decide.mutate(id, { onSuccess: onSettled })}>
          <span className="min-w-0 break-words">
            <span className="block">{name}</span>
            {detail && <span className="block text-[0.95rem] font-normal text-muted">{detail}</span>}
          </span>
          <span className="shrink-0 font-normal tabular-nums text-muted">{formatDistance(metres)}</span>
        </button>
      ))}
      <button type="button" className="min-h-11 self-start underline underline-offset-4" disabled={decide.isPending} onClick={() => decide.mutate(null, { onSuccess: onSettled })}>
        None of these
      </button>
    </div>
  );
}
