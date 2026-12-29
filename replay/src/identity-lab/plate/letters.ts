/** Letters of the annotations. An event keeps its letter: the note and the mark always agree. */

import type { RaceEvent } from '../../data/format';
import type { Race } from '../../data/race';
import { lastEvent } from '../../events/describe';
import { MOST_EVENTS, notable } from '../facts';

const known = new WeakMap<Race, { events: RaceEvent[]; ranks: Map<number, number> }>();

function eventsOf(race: Race) {
  let found = known.get(race);
  if (!found) {
    const events = notable(race);
    found = { events, ranks: new Map(events.map((event, rank) => [event.id, rank])) };
    known.set(race, found);
  }
  return found;
}

/** From a to z, then again: eight annotations are shown at a time, never two with one letter. */
export const letterOf = (race: Race, event: number): string =>
  String.fromCharCode(97 + ((eventsOf(race).ranks.get(event) ?? 0) % 26));

/** The annotated events at a time, the most recent last. */
export function annotated(race: Race, time: number): RaceEvent[] {
  const { events } = eventsOf(race);
  const last = lastEvent(events, time);
  return events.slice(Math.max(0, last + 1 - MOST_EVENTS), last + 1);
}
