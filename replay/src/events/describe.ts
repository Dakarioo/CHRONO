/** Events of the race, told with the data of the journal and nothing else. */

import type { Attempt, RaceEvent } from '../data/format';
import { carNamed, type Race } from '../data/race';
import { fixed, laps, lapTime } from '../data/text';

export const GROUPS = {
  start: 'Départ',
  overtaking: 'Dépassements',
  position: 'Changements de place',
  laps: 'Tours',
  incident: 'Incidents',
  finish: 'Arrivée',
} as const;
export type Group = keyof typeof GROUPS;

const TYPES: Record<string, { label: string; group: Group }> = {
  grid: { label: 'Grille', group: 'start' },
  start: { label: 'Signal', group: 'start' },
  start_reaction: { label: 'Réaction', group: 'start' },
  overtake_attempt: { label: 'Tentative', group: 'overtaking' },
  overtake: { label: 'Dépassement', group: 'overtaking' },
  overtake_failed: { label: 'Tentative sans succès', group: 'overtaking' },
  position_change: { label: 'Changement de place', group: 'position' },
  line_crossing: { label: 'Passage sur la ligne', group: 'laps' },
  best_lap: { label: 'Meilleur tour', group: 'laps' },
  safety: { label: 'Freinage de sécurité', group: 'incident' },
  contact: { label: 'Contact', group: 'incident' },
  off_track: { label: 'Sortie de piste', group: 'incident' },
  retirement: { label: 'Abandon', group: 'incident' },
  finish: { label: 'Arrivée', group: 'finish' },
  race_end: { label: 'Fin de course', group: 'finish' },
};

/** An unknown type comes from a later version: it is shown among the incidents, never hidden. */
export const typeOf = (event: RaceEvent) =>
  TYPES[event.type] ?? { label: event.type, group: 'incident' as Group };

const CAUSES: Record<string, string> = {
  overtake: 'par un dépassement',
  same_attempt: 'au cours d’une même tentative',
  start: 'au départ',
  retirement: 'après son abandon',
  error: 'après son erreur',
  return: 'pendant un retour sur l’axe',
  other: 'pour une cause que le moteur n’a pas identifiée',
};

const REASONS: Record<string, string> = {
  clear_ahead: 'voiture entière devant',
  still_behind: 'toujours derrière à la sortie du virage',
  not_clear: 'à hauteur, mais pas dégagée au virage suivant',
  losing_ground: 'plus lente que la voiture attaquée',
  too_long: 'plus de 30 s de manœuvre',
  no_room: 'une troisième voiture ferme la ligne',
  target_left: 'la voiture attaquée a fini ou abandonné',
  race_over: 'elle a fini ou abandonné',
};

const OUTCOMES: Record<string, string> = {
  success: 'Réussie',
  abandoned: 'Abandonnée',
  cancelled: 'Annulée',
  unfinished: 'Interrompue',
};

export const outcomeText = (attempt: Attempt): string =>
  attempt.outcome === null
    ? 'Sans issue enregistrée'
    : (OUTCOMES[attempt.outcome] ?? attempt.outcome);

export const reasonText = (reason: string | null): string =>
  reason === null ? '' : (REASONS[reason] ?? reason);

export const carLabel = (race: Race, id: string): string => `n° ${carNamed(race, id).number}`;

/**
 * Place on the track, from a distance along the lap.
 *
 * It reads the same for all the versions of the format. In the version 1.0, the `corner` of an
 * attempt was the rank of the braking zone: see `aimedCorner`.
 */
export function whereabouts(race: Race, place: number): string {
  const { corners, length_m } = race.track;
  if (!corners.length) return `à ${fixed(place, 0)} m`;
  const after = (from: number) => (((place - from) % length_m) + length_m) % length_m;
  const inside = corners.find(
    (corner) => after(corner.start_m) <= (corner.end_m - corner.start_m + length_m) % length_m,
  );
  if (inside) return `virage ${cornerTitle(inside)}`;
  const last = corners.reduce((a, b) => (after(a.end_m) <= after(b.end_m) ? a : b));
  const next = corners[(corners.indexOf(last) + 1) % corners.length];
  return `entre les virages ${last.number} et ${next.number}`;
}

/**
 * Corner at which an attempt aims, or `null` if the package does not say it.
 *
 * The packages of the version 1.0 only have the rank of the braking zone. On a track with a bend
 * taken flat out, it is not the number of the corner on the map: better say nothing.
 */
export function aimedCorner(race: Race, attempt: Attempt) {
  if (attempt.braking_zone === null) return null;
  return race.track.corners.find((corner) => corner.number === attempt.corner) ?? null;
}

/** `3`, or `3 (Parabolique)` when the track names its corners. */
export function cornerTitle(corner: { number: number; name: string }): string {
  return /^(T|Virage )?\d+$/.test(corner.name)
    ? `${corner.number}`
    : `${corner.number} (${corner.name})`;
}

const number = (event: RaceEvent, key: string): number => {
  const value = event.data[key];
  return typeof value === 'number' ? value : Number.NaN;
};
const text = (event: RaceEvent, key: string): string => String(event.data[key] ?? '');

/** One factual sentence. The numbers are those of the journal. */
export function tell(race: Race, event: RaceEvent): string {
  const [car, other] = event.cars.map((id) => carLabel(race, id));
  const target = `${other}${event.data.lapping ? ', un attardé' : ''}`;
  const where = event.place_m === null ? '' : whereabouts(race, event.place_m);
  const side = event.data.side === 'left' ? 'par la gauche' : 'par la droite';
  switch (event.type) {
    case 'grid':
      return `${event.cars.length} voitures sur la grille`;
    case 'start':
      return `Signal du départ, ${laps(number(event, 'laps'))} à parcourir`;
    case 'start_reaction':
      return `${car} démarre ${fixed(event.time_s, 2)} s après le signal`;
    case 'overtake_attempt':
      return `${car} attaque ${target}, ${side}, ${where} ; ${fixed(number(event, 'gap_m'), 1)} m d’écart`;
    case 'overtake':
      return `${car} dépasse ${target}, ${side}, ${where}`;
    case 'overtake_failed':
      return `${car} ne dépasse pas ${target} : ${reasonText(text(event, 'reason'))}`;
    case 'position_change':
      return `${car} prend la ${place(number(event, 'to'))} à ${other}, ${
        CAUSES[text(event, 'cause')] ?? text(event, 'cause')
      }`;
    case 'line_crossing':
      return `${car} termine son tour ${number(event, 'laps')} en ${lapTime(number(event, 'lap_time_s'))}`;
    case 'best_lap':
      return `${car} signe le meilleur tour de la course : ${lapTime(number(event, 'lap_time_s'))}`;
    case 'safety':
      return `${car} freine en urgence derrière ${other}, à ${fixed(number(event, 'gap_m'), 1)} m`;
    case 'contact':
      return `Chevauchement entre ${car} et ${other}, ${fixed(number(event, 'depth_m'), 2)} m : défaut de la simulation`;
    case 'off_track':
      return `${car} sort de la piste, ${where}`;
    case 'retirement':
      return `${car} abandonne : ${
        text(event, 'reason') === 'scenario'
          ? 'abandon prévu par le scénario'
          : text(event, 'reason') === 'lost_control'
            ? 'perte de contrôle'
            : text(event, 'reason')
      }`;
    case 'finish':
      return `${car} à l’arrivée après ${laps(number(event, 'laps'))}, en ${lapTime(number(event, 'total_time_s'))}`;
    case 'race_end':
      return 'Toutes les voitures ont fini ou abandonné';
    default:
      return `${event.cars.map((id) => carLabel(race, id)).join(', ')} ${JSON.stringify(event.data)}`;
  }
}

const place = (rank: number): string => `${rank}${rank === 1 ? 're' : 'e'} place`;

/** Rank of the last event at or before a time, or -1. */
export function lastEvent(events: readonly RaceEvent[], time: number): number {
  let low = -1;
  let high = events.length - 1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (events[middle].time_s <= time + 1e-9) low = middle;
    else high = middle - 1;
  }
  return low;
}
