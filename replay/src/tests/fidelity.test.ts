/**
 * What the viewer shows is what the engine wrote.
 *
 * The files of the engine are read here on their own, as text, then compared with what the modules of
 * the viewer give to the screen. `CHRONO_RACES` may name a directory of exports, one per race that
 * comes with the site: they are then compared in full too (see docs/REPLAY_DEVELOPMENT.md).
 */

import { existsSync } from 'node:fs';
import { join } from 'node:path';
import { beforeAll, describe, expect, it } from 'vitest';
import { rowAt } from '../data/positions';
import type { Race } from '../data/race';
import { poseAt } from '../rendering/pose';
import { angleBetween, DEMOS, EXPORT, json, load, PACKAGE, type Row, table } from './fixture';

const races: [string, string, string][] = [['incidents', PACKAGE, EXPORT]];
const others = process.env.CHRONO_RACES;
if (others) {
  for (const name of ['sprint', 'full_race'])
    races.push([name, join(DEMOS, name), join(others, name)]);
}

describe.each(races)('%s', (_, directory, exported) => {
  let race: Race;
  let positions: Row[];

  beforeAll(async () => {
    if (!existsSync(exported)) throw new Error(`${exported} : export absent`);
    race = await load(directory);
    positions = table(exported, 'positions');
    for (let index = 0; index < race.positions.count; index++) await race.positions.load(index);
  }, 60_000);

  it('puts every car at its recorded place at every recorded instant', () => {
    const worst = { place: 0, heading: 0, speed: 0, acceleration: 0 };
    let wrong = 0;
    for (const row of positions) {
      const time = Number(row.time_s);
      const car = race.ranks.get(row.car) ?? -1;
      const slice = race.positions.peek(time);
      const pose = slice && poseAt(race.frame, slice, car, time);
      if (!slice || !pose || pose.interpolated) {
        wrong++;
        continue;
      }
      const { x_m, y_m, heading_rad, speed_mps, acceleration_mps2 } = row;
      worst.place = Math.max(worst.place, Math.hypot(pose.x - +x_m, pose.y - +y_m));
      worst.heading = Math.max(worst.heading, angleBetween(pose.heading, +heading_rad));
      worst.speed = Math.max(worst.speed, Math.abs(slice.speed(pose.row) - +speed_mps));
      worst.acceleration = Math.max(
        worst.acceleration,
        Math.abs(slice.acceleration(pose.row) - +acceleration_mps2),
      );
      const state = race.manifest.states[slice.state(pose.row)];
      if (
        slice.lap(pose.row) !== +row.lap ||
        slice.position(pose.row) !== +row.position ||
        state !== row.state
      ) {
        wrong++;
      }
    }
    expect(positions.length).toBeGreaterThan(5000);
    expect(wrong).toBe(0);
    // The exports round to the millimetre, like the packages.
    expect(worst.place).toBeLessThan(1e-6);
    expect(worst.heading).toBeLessThan(1e-5);
    expect(worst.speed).toBeLessThan(1e-6);
    expect(worst.acceleration).toBeLessThan(1e-6);
  });

  it('shows no car where the engine has none', () => {
    const last = new Map(positions.map((row) => [row.car, Number(row.time_s)]));
    for (const [id, end] of last) {
      const car = race.ranks.get(id) ?? -1;
      expect(race.starters[car].last_s).toBeCloseTo(end, 4);
      for (const later of [end + 0.05, end + 1, race.duration]) {
        const slice = race.positions.peek(Math.min(later, race.duration));
        if (later <= end || later > race.duration || !slice) continue;
        expect(poseAt(race.frame, slice, car, later)).toBeNull();
      }
    }
    expect([...last.keys()].sort()).toEqual(race.starters.map((car) => car.id).sort());
  });

  it('gives the recorded classification at every record', () => {
    const rows = table(exported, 'classification_history');
    const cars = race.starters.length;
    expect(rows).toHaveLength(cars * race.history.times.length);
    for (let index = 0; index < race.history.times.length; index++) {
      const lines = rows.slice(index * cars, (index + 1) * cars);
      const time = Number(lines[0].time_s);
      expect(race.history.indexAt(time)).toBe(index);
      const shown = race.history.standings(index).map((line) => ({
        position: line.position,
        car: race.starters[line.car].id,
        laps: line.laps,
        status: line.status,
        down: line.lapsDown,
      }));
      expect(shown).toEqual(
        lines.map((line) => ({
          position: Number(line.position),
          car: line.car,
          laps: Number(line.laps),
          status: line.status,
          down: Number(line.laps_down),
        })),
      );
      for (const [rank, line] of race.history.standings(index).entries()) {
        const { gap_leader_s, gap_ahead_s } = lines[rank];
        for (const [value, text] of [
          [line.gapLeader, gap_leader_s],
          [line.gapAhead, gap_ahead_s],
        ] as const) {
          if (text === '') expect(value).toBeNaN();
          else expect(Math.abs(value - Number(text))).toBeLessThanOrEqual(5.1e-5);
        }
      }
    }
  });

  it('keeps the events, the attempts and the result untouched', () => {
    const told = json(exported, 'race_events').events;
    const result = json(exported, 'race_result');
    expect(race.events).toEqual(told);
    expect(race.attempts).toHaveLength(result.attempts.length);
    race.attempts.forEach((attempt, rank) => {
      expect(result.attempts[rank]).toMatchObject(attempt);
    });
    expect(race.result.classification).toEqual(result.classification);
    expect(race.duration).toBe(result.race_time_s);
    expect(race.manifest.race.digest).toBe(result.digest);
  });

  it('gives the recorded laps', () => {
    const rows = table(exported, 'laps').filter((row) => row.completed === '1');
    const shown = race.laps.flatMap(({ car, laps }) =>
      laps.map((lap) => ({
        car,
        lap: lap.lap,
        sectors: lap.sectors_s,
        // The engine counts the corners with a mistake: one corner may hold a slide and an outing.
        errors: new Set(lap.errors.map((error) => error.corner)).size,
      })),
    );
    expect(shown).toEqual(
      rows.map((row) => ({
        car: row.car,
        lap: Number(row.lap),
        sectors: [row.sector_1_s, row.sector_2_s, row.sector_3_s].map(Number),
        errors: Number(row.errors),
      })),
    );
    // The race times the first lap from the signal. The end of a lap is the crossing of the line.
    const crossings = race.events.filter((event) => event.type === 'line_crossing');
    for (const event of crossings) {
      const laps = race.laps[race.ranks.get(event.cars[0]) ?? -1].laps;
      const lap = laps[Number(event.data.laps) - 1];
      expect(lap.end_s).toBeCloseTo(event.time_s, 3);
      expect(lap.lap_time_s).toBeCloseTo(Number(event.data.lap_time_s), 6);
    }
    expect(crossings).toHaveLength(shown.length);
  });

  it('gives the charts every record of a car, once', async () => {
    for (const [car, { id }] of race.starters.entries()) {
      const rows = positions.filter((row) => row.car === id);
      const series = await race.positions.series(car);
      expect(series.time).toHaveLength(rows.length);
      rows.forEach((row, rank) => {
        if (
          Math.abs(series.time[rank] - Number(row.time_s)) > 5.1e-5 ||
          Math.abs(series.speed[rank] - Number(row.speed_mps)) > 1e-6 ||
          series.position[rank] !== Number(row.position)
        ) {
          throw new Error(`${id} : relevé ${rank} différent`);
        }
      });
    }
  }, 60_000);

  it('never jumps between two frames, whatever the car', () => {
    // At most what the fastest recorded speed allows, everywhere, slices and laps included.
    const fastest = Math.max(...positions.slice(0, 1e5).map((row) => Number(row.speed_mps)));
    const step = 1 / 60;
    const before = new Map<number, { x: number; y: number; heading: number }>();
    let [largest, turned] = [0, 0];
    for (let time = 0; time < race.duration; time += step) {
      const slice = race.positions.peek(time);
      if (!slice) throw new Error('tranche absente');
      for (let car = 0; car < race.starters.length; car++) {
        const pose = poseAt(race.frame, slice, car, time);
        const last = before.get(car);
        if (pose && last) {
          largest = Math.max(largest, Math.hypot(pose.x - last.x, pose.y - last.y));
          turned = Math.max(turned, angleBetween(pose.heading, last.heading));
        }
        if (pose) before.set(car, pose);
        else before.delete(car);
      }
    }
    expect(largest).toBeGreaterThan(0.5);
    expect(largest).toBeLessThan(fastest * step * 1.1);
    expect(turned).toBeLessThan(0.05);
  }, 60_000);

  it('finds the rows of any time', () => {
    const slice = race.positions.peek(0);
    if (!slice) throw new Error('tranche absente');
    expect(rowAt(slice, 0, -0.01)).toBe(-1);
    expect(slice.time(rowAt(slice, 0, 0.1499))).toBeCloseTo(0.1, 6);
    expect(slice.time(rowAt(slice, 0, 0.2))).toBeCloseTo(0.2, 6);
  });
});
