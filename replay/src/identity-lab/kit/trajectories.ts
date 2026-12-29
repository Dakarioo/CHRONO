/**
 * The two cars of an attempt, over the few seconds around it.
 *
 * Everything is read in the records: distance along the axis, distance to the axis, speed. The gap is
 * the difference between the two recorded distances, laps taken away for a car that is lapped. It is
 * measured from centre to centre, like the gap that the engine gives for the start of an attempt.
 */

import { useEffect, useState } from 'react';
import type { Attempt } from '../../data/format';
import type { Race } from '../../data/race';
import { sequenceOf } from '../../events/Overtakes';
import { lastAt } from '../../telemetry/series';

export interface Path {
  time: number[];
  /** Metres since the start of the lap in which the attacker begins the attempt. */
  place: number[];
  /** Metres to the left of the axis. */
  aside: number[];
  speed: number[];
}

export interface Duel {
  attempt: number;
  from: number;
  to: number;
  attacker: Path;
  target: Path;
  /** Metres by which the target is ahead, at the times when both cars are recorded. */
  gap: { time: number[]; metres: number[] };
  /** Edges of the road over the places of the two cars, to the left (positive) and to the right. */
  road: { place: number[]; left: number[]; right: number[] };
}

async function pathOf(race: Race, car: number, from: number, to: number): Promise<Path> {
  const path: Path = { time: [], place: [], aside: [], speed: [] };
  const { positions } = race;
  for (let index = positions.indexAt(from); index <= positions.indexAt(to); index++) {
    const slice = await positions.load(index);
    for (let row = slice.table.starts[car]; row < slice.table.starts[car + 1]; row++) {
      const time = slice.time(row);
      const last = path.time.at(-1);
      if (time < from - 1e-6 || time > to + 1e-6 || (last !== undefined && time <= last)) continue;
      path.time.push(time);
      path.place.push(slice.progress(row));
      path.aside.push(slice.lateral(row));
      path.speed.push(slice.speed(row) * 3.6);
    }
  }
  return path;
}

/** Distance from the axis to each edge at a place of the lap, in metres. */
export function widthAt(race: Race, place: number): { left: number; right: number } {
  const { axis, left, right, length_m } = race.track;
  const count = axis.x_m.length;
  const rank = Math.round((((place % length_m) + length_m) % length_m) / (length_m / count));
  const i = rank % count;
  const away = (side: { x_m: number[]; y_m: number[] }) =>
    Math.hypot(side.x_m[i] - axis.x_m[i], side.y_m[i] - axis.y_m[i]);
  return { left: away(left), right: -away(right) };
}

export async function duelOf(race: Race, attempt: Attempt): Promise<Duel> {
  const { from, to } = sequenceOf(attempt, race.duration);
  const ranks = [attempt.attacker, attempt.target].map((id) => race.ranks.get(id) ?? 0);
  const [attacker, target] = await Promise.all(ranks.map((car) => pathOf(race, car, from, to)));
  const length = race.track.length_m;
  const start = Math.max(0, lastAt(attacker.time, attempt.started_s));
  const same = Math.max(0, lastAt(target.time, attempt.started_s));
  const lap = Math.floor(attacker.place[start] / length) * length;
  // A lapped car is whole laps behind: they are taken away, to set the two cars side by side.
  const behind = Math.round((attacker.place[start] - target.place[same]) / length) * length;
  attacker.place = attacker.place.map((place) => place - lap);
  target.place = target.place.map((place) => place - lap + behind);
  const gap: Duel['gap'] = { time: [], metres: [] };
  let j = 0;
  attacker.time.forEach((time, i) => {
    while (j < target.time.length && target.time[j] < time - 1e-6) j++;
    if (j < target.time.length && Math.abs(target.time[j] - time) < 1e-6) {
      gap.time.push(time);
      gap.metres.push(target.place[j] - attacker.place[i]);
    }
  });
  const places = [...attacker.place, ...target.place];
  const road: Duel['road'] = { place: [], left: [], right: [] };
  for (let place = Math.min(...places) - 20; place <= Math.max(...places) + 20; place += 5) {
    const { left, right } = widthAt(race, place);
    road.place.push(place);
    road.left.push(left);
    road.right.push(right);
  }
  return { attempt: attempt.id, from, to, attacker, target, gap, road };
}

/** The duel of an attempt, or `null` while its records are being read. */
export function useDuel(race: Race, attempt: Attempt | null): Duel | null {
  const [found, setFound] = useState<Duel | null>(null);
  useEffect(() => {
    if (!attempt) return undefined;
    let wanted = true;
    duelOf(race, attempt).then(
      (duel) => wanted && setFound(duel),
      () => undefined,
    );
    return () => {
      wanted = false;
    };
  }, [race, attempt]);
  return found && found.attempt === attempt?.id ? found : null;
}

/** Recorded value at or just before a time, or `NaN` outside the records. */
export function valueAt(time: readonly number[], values: readonly number[], at: number): number {
  const rank = lastAt(time, at);
  if (rank < 0 || at > (time.at(-1) ?? -Infinity) + 0.11) return Number.NaN;
  return values[rank];
}

/** The same, between two records: only to move a mark smoothly, never to write a figure. */
export function between(time: readonly number[], values: readonly number[], at: number): number {
  const rank = lastAt(time, at);
  if (rank < 0) return Number.NaN;
  if (rank >= time.length - 1) return at > time[time.length - 1] + 0.11 ? Number.NaN : values[rank];
  const share = (at - time[rank]) / (time[rank + 1] - time[rank]);
  return values[rank] + share * (values[rank + 1] - values[rank]);
}

/**
 * Heading of the axis halfway through an attempt, from the places that the journal gives. The close
 * view is turned by it: the cars then go from left to right, as on the road laid flat.
 */
export function headingOf(race: Race, attempt: Attempt): number {
  const places = race.events
    .filter((event) => event.data.attempt === attempt.id && event.place_m !== null)
    .map((event) => event.place_m ?? 0);
  if (!places.length) return 0;
  const length = race.track.length_m;
  const [start, end] = [places[0], places[places.length - 1]];
  const middle = start + ((((end - start) % length) + length) % length) / 2;
  const [a, b] = [race.frame.point(middle - 1, 0), race.frame.point(middle + 1, 0)];
  return Math.atan2(b.y - a.y, b.x - a.x);
}

/** Distances at which the attempt starts, the cars are level, and it ends. */
export function marksOf(duel: Duel, attempt: Attempt) {
  const at = (time: number | null) =>
    time === null ? null : valueAt(duel.attacker.time, duel.attacker.place, time);
  return { start: at(attempt.started_s), level: at(attempt.level_s), end: at(attempt.ended_s) };
}
