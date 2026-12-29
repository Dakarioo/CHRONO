/** Facts that follow the clock. A component only renders again when what it shows has changed. */

import { useCallback, useEffect, useMemo, useState } from 'react';
import type { RaceEvent } from '../../data/format';
import { rowAt, type Series } from '../../data/positions';
import type { Race } from '../../data/race';
import { lapTime } from '../../data/text';
import { lastEvent } from '../../events/describe';
import type { Clock } from '../../playback/clock';
import { useClock } from '../../playback/useClock';
import {
  entrant,
  type Fact,
  factsAt,
  fastest,
  lapsOf,
  type Measure,
  measureAt,
  notable,
  type Passage,
  type Phase,
  phaseAt,
  type Row,
  rowsAt,
} from '../facts';

export function useRows(race: Race, clock: Clock): Row[] {
  const index = useClock(
    clock,
    useCallback((c: Clock) => race.history.indexAt(c.time), [race]),
  );
  return useMemo(() => rowsAt(race, index), [race, index]);
}

/** Last record of a car: ten times per second at most, like the records. */
export function useMeasure(race: Race, clock: Clock, car: number): Measure | null {
  const row = useClock(
    clock,
    useCallback(
      (c: Clock) => {
        const slice = race.positions.peek(c.time);
        if (!slice || !measureAt(race, car, c.time)) return '';
        return `${slice.index}/${rowAt(slice, car, c.time)}`;
      },
      [race, car],
    ),
  );
  // biome-ignore lint/correctness/useExhaustiveDependencies: `row` tells when the record changes.
  return useMemo(() => measureAt(race, car, clock.time), [race, car, clock, row]);
}

export function useFacts(race: Race, clock: Clock): Fact[] {
  const events = useMemo<RaceEvent[]>(() => notable(race), [race]);
  const last = useClock(
    clock,
    useCallback((c: Clock) => lastEvent(events, c.time), [events]),
  );
  return useMemo(
    () => (last < 0 ? [] : factsAt(race, events, events[last].time_s)),
    [race, events, last],
  );
}

export function useLaps(race: Race, clock: Clock, car: number) {
  const count = useClock(
    clock,
    useCallback((c: Clock) => lapsOf(race, car, c.time).length, [race, car]),
  );
  return useMemo(() => race.laps[car].laps.slice(0, count), [race, car, count]);
}

/** Everything that a direction may say of the selected car, now. */
export function useSelected(race: Race, clock: Clock, car: number) {
  const rows = useRows(race, clock);
  const laps = useLaps(race, clock, car);
  return {
    who: useMemo(() => entrant(race, car), [race, car]),
    now: useMeasure(race, clock, car),
    own: rows.find((row) => row.car === car),
    last: lapTime(laps.at(-1)?.lap_time_s ?? null),
    best: lapTime(fastest(laps)?.lap_time_s ?? null),
  };
}

export function usePhase(passage: Passage, clock: Clock): Phase {
  return useClock(
    clock,
    useCallback((c: Clock) => phaseAt(passage, c.time), [passage]),
  );
}

/** Whether the engine has recorded the outcome of an attempt, or never will. */
export const useKnown = (passage: Passage, clock: Clock): boolean =>
  usePhase(passage, clock) === 'after' || passage.ended === null;

/** Records of a car over the race. `null` while they are being read. */
export function useSeries(race: Race, car: number): Series | null {
  const [found, setFound] = useState<{ car: number; series: Series } | null>(null);
  useEffect(() => {
    let wanted = true;
    race.positions.series(car).then(
      (series) => wanted && setFound({ car, series }),
      // The playback reports the slices that cannot be read.
      () => undefined,
    );
    return () => {
      wanted = false;
    };
  }, [race, car]);
  return found?.car === car ? found.series : null;
}

/** Whether the user asked the system for less motion. */
export function useLessMotion(): boolean {
  const [query] = useState(() => window.matchMedia('(prefers-reduced-motion: reduce)'));
  const [less, setLess] = useState(query.matches);
  useEffect(() => {
    const change = () => setLess(query.matches);
    query.addEventListener('change', change);
    return () => query.removeEventListener('change', change);
  }, [query]);
  return less;
}
