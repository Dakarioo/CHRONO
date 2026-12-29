/**
 * What every direction shows, read once in the files of the race.
 *
 * The directions receive these facts already read and written out: a direction may place, size or
 * colour a value, but it has no way of computing another one. The texts are those of the viewer.
 */

import type { Attempt, Classified, Lap, RaceEvent } from '../data/format';
import { rowAt } from '../data/positions';
import { carNamed, type Race } from '../data/race';
import { fixed, gapText, laps, lapTime, STATE, STATUS, word } from '../data/text';
import {
  aimedCorner,
  carLabel,
  cornerTitle,
  lastEvent,
  outcomeText,
  reasonText,
  tell,
} from '../events/describe';
import { sequenceOf } from '../events/Overtakes';

/** Events shown beside the race. The passages on the line and the grid would hide the others. */
const NOTABLE = new Set([
  'start',
  'overtake_attempt',
  'overtake',
  'overtake_failed',
  'best_lap',
  'off_track',
  'safety',
  'contact',
  'retirement',
  'finish',
  'race_end',
]);
/** The same number for every direction: none may look lighter by showing less. */
export const MOST_EVENTS = 8;

export interface Entrant {
  /** Rank among the starters: what the clock, the map and the choices use. */
  car: number;
  id: string;
  number: number;
  driver: string;
  vehicle: string;
  /** Rank of the model of the car among those of the race. */
  model: number;
}

export interface Row extends Entrant {
  position: number;
  /** Places gained since the grid. */
  gained: number;
  laps: number;
  gap: string;
  ahead: string;
  /** Seconds behind the leader, or `null` from one lap down. */
  seconds: number | null;
  status: string;
  running: boolean;
}

export function modelsOf(race: Race): { id: string; name: string }[] {
  const found = new Map(race.manifest.cars.map(({ vehicle }) => [vehicle.id, vehicle.name]));
  return [...found].sort(([a], [b]) => (a < b ? -1 : 1)).map(([id, name]) => ({ id, name }));
}

export function entrant(race: Race, car: number): Entrant {
  const { id, number, driver, vehicle } = race.starters[car];
  return {
    car,
    id,
    number,
    driver: driver.name,
    vehicle: vehicle.name,
    model: modelsOf(race).findIndex((model) => model.id === vehicle.id),
  };
}

/** Classification of one record of the history, from the first car to the last. */
export function rowsAt(race: Race, index: number): Row[] {
  return race.history.standings(index).map((line) => {
    const { position, lapsDown, gapLeader, gapAhead } = line;
    const { grid } = race.starters[line.car];
    return {
      ...entrant(race, line.car),
      position,
      gained: (grid ?? position) - position,
      laps: line.laps,
      gap: gapText(position, lapsDown, gapLeader),
      ahead: position === 1 ? '–' : gapText(position, 0, gapAhead),
      seconds: lapsDown >= 1 || Number.isNaN(gapLeader) ? null : gapLeader,
      status: word(STATUS, line.status),
      running: line.status === 'running',
    };
  });
}

export interface Measure {
  /** Kilometres per hour, and metres per second squared. */
  speed: number;
  acceleration: number;
  lap: number;
  position: number;
  /** Distance from the line in this lap, in metres. */
  place: number;
  state: string;
  code: string;
}

/** Last record of a car at a time, or `null` when it is not on the track. */
export function measureAt(race: Race, car: number, time: number): Measure | null {
  const slice = race.positions.peek(time);
  const row = slice ? rowAt(slice, car, time) : -1;
  if (!slice || row < 0) return null;
  // The last record of a car that has finished or retired: it is gone right after.
  if (row === slice.table.starts[car + 1] - 1 && time - slice.time(row) > 1e-6) return null;
  const code = race.manifest.states[slice.state(row)];
  const length = race.track.length_m;
  return {
    speed: slice.speed(row) * 3.6,
    acceleration: slice.acceleration(row),
    lap: slice.lap(row),
    position: slice.position(row),
    place: ((slice.progress(row) % length) + length) % length,
    state: word(STATE, code),
    code,
  };
}

/** Laps that a car has completed at a time. Those to come are not given away. */
export function lapsOf(race: Race, car: number, time: number): Lap[] {
  return race.laps[car].laps.filter((lap) => lap.end_s <= time + 1e-6);
}

export const fastest = (list: readonly Lap[]): Lap | null =>
  list.reduce<Lap | null>(
    (best, lap) => (!best || lap.lap_time_s < best.lap_time_s ? lap : best),
    null,
  );

export interface Fact {
  id: number;
  time: number;
  type: string;
  text: string;
  /** Rank of the cars concerned, the main one first. */
  cars: number[];
  place: number | null;
  /** Whether the car passed is a lap down, or more: no place is at stake. */
  lapping: boolean;
  attempt: number | null;
}

const factOf = (race: Race, event: RaceEvent): Fact => ({
  id: event.id,
  time: event.time_s,
  type: event.type,
  // A line never begins with a unit, a colon or a semicolon.
  text: tell(race, event)
    .replace(/(\d) (m|s)\b/g, '$1\u00a0$2')
    .replace(/ ([:;])/g, '\u00a0$1'),
  cars: event.cars.map((id) => race.ranks.get(id) ?? -1),
  place: event.place_m,
  lapping: event.data.lapping === true,
  attempt: typeof event.data.attempt === 'number' ? event.data.attempt : null,
});

export const notable = (race: Race): RaceEvent[] =>
  race.events.filter((event) => NOTABLE.has(event.type));

/** The last notable events at a time, the most recent first. */
export function factsAt(race: Race, events: readonly RaceEvent[], time: number): Fact[] {
  const last = lastEvent(events, time);
  return events
    .slice(Math.max(0, last + 1 - MOST_EVENTS), last + 1)
    .reverse()
    .map((event) => factOf(race, event));
}

export type Phase = 'before' | 'during' | 'level' | 'after';

export interface Passage {
  id: number;
  attacker: Entrant;
  target: Entrant;
  lapping: boolean;
  started: number;
  ended: number | null;
  level: number | null;
  /** Seconds from the decision to the outcome. */
  lasted: number | null;
  success: boolean;
  outcome: string;
  reason: string;
  side: string;
  kind: string;
  corner: string;
  startGap: number;
  attackerSpeed: number;
  targetSpeed: number;
}

export function passageOf(race: Race, attempt: Attempt): Passage {
  const corner = aimedCorner(race, attempt);
  return {
    id: attempt.id,
    attacker: entrant(race, race.ranks.get(attempt.attacker) ?? 0),
    target: entrant(race, race.ranks.get(attempt.target) ?? 0),
    lapping: attempt.lapping,
    started: attempt.started_s,
    ended: attempt.ended_s,
    level: attempt.level_s,
    lasted: attempt.ended_s === null ? null : attempt.ended_s - attempt.started_s,
    success: attempt.outcome === 'success',
    outcome: outcomeText(attempt),
    reason: reasonText(attempt.reason),
    side: attempt.side === 'left' ? 'par la gauche' : 'par la droite',
    kind: attempt.kind === 'straight' ? 'en ligne droite' : 'au freinage',
    corner: corner ? `vers le virage ${cornerTitle(corner)}` : 'virage non précisé',
    startGap: attempt.start_gap_m,
    attackerSpeed: attempt.attacker_speed_mps * 3.6,
    targetSpeed: attempt.target_speed_mps * 3.6,
  };
}

export function phaseAt(passage: Passage, time: number): Phase {
  if (time < passage.started - 1e-6) return 'before';
  if (passage.ended !== null && time >= passage.ended - 1e-6) return 'after';
  return passage.level !== null && time >= passage.level - 1e-6 ? 'level' : 'during';
}

export const PHASE: Record<Phase, string> = {
  before: 'Avant la tentative',
  during: 'Tentative en cours',
  level: 'À hauteur',
  after: 'Tentative terminée',
};

/** Attempt to show at a time when none is chosen: the last one begun, else the first one. */
export function attemptNear(race: Race, time: number): Attempt | null {
  return race.attempts.findLast((item) => item.started_s <= time) ?? race.attempts[0] ?? null;
}

/** The chosen attempt as long as the clock is in its sequence, else the one of the moment. */
export function attemptFor(race: Race, chosen: Attempt | null, time: number): Attempt | null {
  if (chosen) {
    const { from, to } = sequenceOf(chosen, race.duration);
    if (time >= from - 1e-6 && time <= to + 1e-6) return chosen;
  }
  return attemptNear(race, time);
}

/** A car that did not start has the rank -1: it has a line in the result, and no record. */
export interface Finisher extends Entrant {
  position: string;
  first: boolean;
  classified: boolean;
  grid: string;
  laps: number;
  time: string;
  gap: string;
  /** Seconds behind the winner, for those of the same lap. */
  seconds: number | null;
  best: string;
  overtakes: number;
  lapped: number;
  status: string;
}

function finisher(race: Race, line: Classified): Finisher {
  const car = race.ranks.get(line.car) ?? -1;
  const { vehicle, driver } = carNamed(race, line.car);
  return {
    car,
    id: line.car,
    number: line.number,
    driver: driver.name,
    vehicle: vehicle.name,
    model: modelsOf(race).findIndex((model) => model.id === vehicle.id),
    position: line.position === null ? '–' : String(line.position),
    first: line.position === 1,
    classified: line.position !== null,
    grid: line.grid === null ? '–' : String(line.grid),
    laps: line.laps,
    time: lapTime(line.total_time_s),
    gap:
      line.position === 1
        ? 'Vainqueur'
        : line.gap_s !== null
          ? `+${fixed(line.gap_s, 3)}`
          : line.total_time_s !== null
            ? `+${laps(line.laps_down)}`
            : '–',
    seconds: line.gap_s,
    best: lapTime(line.best_lap_s),
    overtakes: line.overtakes,
    lapped: line.lapped_cars_passed,
    status: word(STATUS, line.status),
  };
}

export interface Outcome {
  lines: Finisher[];
  winner: Finisher | null;
  /** The figures of the race: name, value, detail. */
  figures: { key: string; label: string; value: string; detail: string }[];
  /** What the race is remembered for, from the journal alone. */
  story: Fact[];
}

const STORY = new Set(['retirement', 'off_track', 'contact', 'safety', 'best_lap']);

export function outcomeOf(race: Race): Outcome {
  const { classification, statistics } = race.result;
  const lines = classification.map((line) => finisher(race, line));
  const best = classification
    .filter((line) => line.best_lap_s !== null)
    .sort((a, b) => (a.best_lap_s ?? 0) - (b.best_lap_s ?? 0))[0];
  const attempts = Object.values(statistics.attempts).reduce((a, b) => a + b, 0);
  const winner = lines[0]?.first ? lines[0] : null;
  const wins = race.events.filter((event) => event.type === 'finish').slice(0, 1);
  return {
    lines,
    winner,
    figures: [
      {
        key: 'best',
        label: 'Meilleur tour',
        value: lapTime(best?.best_lap_s ?? null),
        detail: best ? `n° ${best.number}, tour ${best.best_lap}` : '',
      },
      {
        key: 'overtakes',
        label: 'Dépassements',
        value: String(statistics.attempts.success ?? 0),
        detail: `sur ${attempts} tentatives, dont ${statistics.lapping_attempts} sur des attardés`,
      },
      {
        key: 'finished',
        label: 'Classées',
        value: String(statistics.finished),
        detail: `sur ${statistics.starters} voitures au départ`,
      },
      {
        key: 'retired',
        label: 'Abandons',
        value: String(statistics.retired),
        detail: 'avant l’arrivée',
      },
      {
        key: 'off',
        label: 'Sorties de piste',
        value: String(statistics.off_track),
        detail: 'signalées par le moteur',
      },
      {
        key: 'contacts',
        label: 'Contacts',
        value: String(statistics.contacts),
        detail:
          statistics.closest_m === null ? '' : `${fixed(statistics.closest_m, 2)} m au plus près`,
      },
    ],
    story: [
      ...race.events.filter(
        (event) =>
          STORY.has(event.type) || (event.type === 'position_change' && event.data.to === 1),
      ),
      ...wins,
    ].map((event) => factOf(race, event)),
  };
}

export const label = (race: Race, car: number): string => carLabel(race, race.starters[car].id);
