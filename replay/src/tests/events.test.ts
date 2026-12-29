/** Texts of the events, series of the charts, choices of the user. */

import { join } from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { initialUi, reduce } from '../app/state';
import type { RaceEvent } from '../data/format';
import type { Race } from '../data/race';
import {
  aimedCorner,
  lastEvent,
  outcomeText,
  reasonText,
  tell,
  typeOf,
  whereabouts,
} from '../events/describe';
import { sequenceOf } from '../events/Overtakes';
import { modelColours } from '../rendering/theme';
import { align, lastAt, runs } from '../telemetry/series';
import { DEMOS, load, OLD_PACKAGE } from './fixture';

describe.each(['sprint', 'full_race', 'incidents'])('the journal of %s', (name) => {
  let race: Race;
  beforeAll(async () => {
    race = await load(name === 'incidents' ? undefined : join(DEMOS, name));
  });

  it('is told in full sentences, with known words only', () => {
    for (const event of race.events) {
      const text = tell(race, event);
      expect(text).not.toMatch(/undefined|NaN|null|\[object|[a-z]_[a-z]/);
      expect(text.length).toBeGreaterThan(8);
      expect(typeOf(event).label).not.toBe(event.type);
    }
  });

  it('gives an outcome and a reason to every attempt', () => {
    for (const attempt of race.attempts) {
      expect(outcomeText(attempt)).toMatch(/^(Réussie|Abandonnée|Annulée|Interrompue)$/);
      expect(reasonText(attempt.reason)).not.toMatch(/_|^$/);
      const { from, to } = sequenceOf(attempt, race.duration);
      expect(from).toBeLessThanOrEqual(attempt.started_s);
      expect(to).toBeGreaterThanOrEqual(attempt.ended_s ?? attempt.started_s);
      expect(to).toBeLessThanOrEqual(race.duration);
    }
  });

  it('locates the attempts at the corners of the map', () => {
    const { corners } = race.track;
    for (const event of race.events) {
      if (event.place_m === null) continue;
      const text = whereabouts(race, event.place_m);
      const inside = corners.find(
        (corner) => (event.place_m ?? 0) >= corner.start_m && (event.place_m ?? 0) <= corner.end_m,
      );
      if (inside) expect(text).toMatch(new RegExp(`^virage ${inside.number}\\b`));
      else expect(text).toMatch(/^entre les virages \d+ et \d+$|^virage/);
    }
  });

  it('names the corner of the map at which every attempt aims', () => {
    const { length_m } = race.track;
    for (const attempt of race.attempts) {
      const corner = aimedCorner(race, attempt);
      const start = race.events.find(
        (event) => event.type === 'overtake_attempt' && event.data.attempt === attempt.id,
      );
      if (!corner || start?.place_m == null) throw new Error(`attempt ${attempt.id}`);
      // It is ahead of the car when the attempt starts, by less than half a lap.
      const ahead = (corner.end_m - start.place_m + length_m) % length_m;
      expect(ahead).toBeLessThan(length_m / 2);
    }
  });
});

describe('a package of CHRONO 0.5, in the version 1.0 of the format', () => {
  it('is still read, and does not pass a braking zone off as a corner', async () => {
    const race = await load(OLD_PACKAGE);
    expect(race.manifest.version).toBe('1.0.0');
    expect(race.attempts.map((attempt) => attempt.corner)).toEqual([2, 3, 4]);
    for (const attempt of race.attempts) {
      expect(attempt.braking_zone).toBeNull();
      expect(aimedCorner(race, attempt)).toBeNull();
    }
    for (const event of race.events) expect(tell(race, event).length).toBeGreaterThan(8);
    const last = race.positions.count - 1;
    await race.positions.load(last);
    expect(race.positions.peek(last)).toBeTruthy();
  });
});

describe('the events that the races of the tests do not have', () => {
  it('are told too', async () => {
    const race = await load();
    const event = (type: string, data: Record<string, unknown>): RaceEvent => ({
      ...race.events[5],
      type,
      cars: ['car08', 'car27'],
      data,
    });
    expect(tell(race, event('safety', { gap_m: 1.234 }))).toBe(
      'n° 8 freine en urgence derrière n° 27, à 1,2 m',
    );
    expect(tell(race, event('contact', { depth_m: 0.05 }))).toMatch(/défaut de la simulation/);
    // From a later version: shown as it is, among the incidents.
    expect(typeOf(event('pit_stop', {}))).toEqual({ label: 'pit_stop', group: 'incident' });
    expect(tell(race, event('pit_stop', {}))).toContain('n° 8');
  });

  it('are found by their time', async () => {
    const { events } = await load();
    expect(lastEvent(events, -1)).toBe(-1);
    expect(lastEvent(events, 1e9)).toBe(events.length - 1);
    const rank = events.findIndex((event) => event.type === 'off_track');
    expect(lastEvent(events, events[rank].time_s)).toBe(rank);
    expect(lastEvent(events, events[rank].time_s - 0.001)).toBe(rank - 1);
  });
});

describe('the series of the charts', () => {
  it('keep their own instants and their holes', () => {
    expect(align({ time: [0, 1], values: [5, Number.NaN] }, null)).toEqual([
      [0, 1],
      [5, null],
    ]);
    expect(
      align({ time: [0, 1, 2], values: [1, 2, 3] }, { time: [1, 1.5], values: [8, 9] }),
    ).toEqual([
      [0, 1, 1.5, 2],
      [1, 2, null, 3],
      [null, 8, 9, null],
    ]);
  });

  it('are found by their time', () => {
    const times = [0, 0.1, 0.2, 0.3];
    expect([-1, 0, 0.15, 0.2, 9].map((time) => lastAt(times, time))).toEqual([-1, 0, 1, 2, 3]);
    expect(lastAt([], 1)).toBe(-1);
  });

  it('are cut into periods that follow one another', () => {
    expect(runs([0, 1, 2, 3, 4], [7, 7, 2, 2, 7])).toEqual([
      { state: 7, from: 0, to: 2 },
      { state: 2, from: 2, to: 4 },
      { state: 7, from: 4, to: 4 },
    ]);
  });
});

describe('the choices of the user', () => {
  const start = initialUi(0);

  it('stay consistent', () => {
    const compared = reduce(start, { type: 'compare', car: 3 });
    expect(compared.compared).toBe(3);
    expect(reduce(compared, { type: 'select', car: 3 })).toMatchObject({
      selected: 3,
      compared: null,
    });
    expect(reduce(start, { type: 'compare', car: 0 }).compared).toBeNull();
    const followed = reduce(start, { type: 'follow', on: true });
    expect(followed.follow).toBe(true);
    expect(reduce(followed, { type: 'select', car: null }).follow).toBe(false);
    expect(reduce(initialUi(null), { type: 'follow', on: true }).follow).toBe(false);
    expect(reduce({ ...start, results: true }, { type: 'tab', tab: 'events' }).results).toBe(false);
  });

  it('keep at most four instants, in order, once each', () => {
    let ui = start;
    for (const time of [50, 10, 10, 30, 20, 40]) ui = reduce(ui, { type: 'addMoment', time });
    expect(ui.moments).toEqual([20, 30, 40, 50]);
    expect(reduce(ui, { type: 'removeMoment', time: 30 }).moments).toEqual([20, 40, 50]);
  });

  it('give one colour to each model, the same one all along', () => {
    const colours = modelColours(['a', 'b', 'a', 'c', 'd', 'e']);
    expect(new Set([colours.get('a'), colours.get('b'), colours.get('c')]).size).toBe(3);
    // Beyond three, the models share a grey: the numbers identify the cars.
    expect(colours.get('d')).toBe(colours.get('e'));
  });
});
