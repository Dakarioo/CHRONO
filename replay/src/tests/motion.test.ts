/** Interpolation, geometry of the track, camera. */

import { beforeAll, describe, expect, it } from 'vitest';
import type { Slice } from '../data/positions';
import type { Race } from '../data/race';
import { boundsOf, fitAll, toScreen, toTrack, zoomAt } from '../rendering/camera';
import type { Frame } from '../rendering/frame';
import { poseAt } from '../rendering/pose';
import { angleBetween, load } from './fixture';

let race: Race;
let first: Slice;
beforeAll(async () => {
  race = await load();
  first = await race.positions.load(0);
});

/** Slice with one car, from its records: time, progress, lateral, speed, heading. */
function slice(frame: Frame, records: [number, number, number, number, number][]): Slice {
  const points = records.map(([, s, n]) => frame.point(s, n));
  const column = (rank: number) => (row: number) => records[row][rank];
  return {
    table: { starts: [0, records.length] },
    time: column(0),
    progress: column(1),
    lateral: column(2),
    speed: column(3),
    heading: column(4),
    x: (row: number) => points[row].x,
    y: (row: number) => points[row].y,
  } as unknown as Slice;
}

describe('the interpolation', () => {
  it('goes through the records and stays between them', () => {
    const row = first.table.starts[1] + 80;
    const [from, to] = [first.time(row), first.time(row + 1)];
    let last = -1;
    for (let share = 0; share <= 1; share += 0.1) {
      const pose = poseAt(race.frame, first, 1, from + share * (to - from));
      if (!pose) throw new Error('aucune pose');
      const done = Math.hypot(pose.x - first.x(row), pose.y - first.y(row));
      expect(done).toBeGreaterThan(last);
      expect(pose.interpolated).toBe(share > 0 && share < 1 - 1e-9);
      last = done;
    }
    expect(last).toBeCloseTo(
      Math.hypot(first.x(row + 1) - first.x(row), first.y(row + 1) - first.y(row)),
      9,
    );
  });

  it('follows the speeds: from standstill, a quarter of the way at half the time', () => {
    const [frame] = [race.frame];
    const made = slice(frame, [
      [0, 100, 0, 0, 0],
      [1, 102, 0, 4, 0],
      [2, 102, 0, 0, 0],
    ]);
    const at = (time: number) => poseAt(frame, made, 0, time);
    const start = frame.point(100, 0);
    const middle = at(0.5);
    expect(Math.hypot((middle?.x ?? 0) - start.x, (middle?.y ?? 0) - start.y)).toBeCloseTo(0.5, 2);
    // Two records at the same place: the car stays there.
    expect(at(1.5)).toMatchObject({ x: frame.point(102, 0).x, y: frame.point(102, 0).y });
  });

  it('crosses the start line without turning back', () => {
    const { frame } = race;
    const made = slice(frame, [
      [0, frame.length - 3, 1, 60, 0],
      [0.1, frame.length + 3, 1, 60, 0],
    ]);
    const line = frame.point(0, 1);
    const middle = poseAt(frame, made, 0, 0.05);
    expect(Math.hypot((middle?.x ?? 0) - line.x, (middle?.y ?? 0) - line.y)).toBeLessThan(1e-3);
    for (let time = 0; time <= 0.1; time += 0.01) {
      const pose = poseAt(frame, made, 0, time);
      expect(Math.hypot((pose?.x ?? 1e9) - line.x, (pose?.y ?? 1e9) - line.y)).toBeLessThan(3.01);
    }
  });

  it('turns by the shortest way when the angle jumps from pi to minus pi', () => {
    const made = slice(race.frame, [
      [0, 0, 0, 10, Math.PI - 0.02],
      [0.1, 1, 0, 10, -Math.PI + 0.04],
    ]);
    const pose = poseAt(race.frame, made, 0, 0.05);
    expect(angleBetween(pose?.heading ?? 0, Math.PI + 0.01)).toBeLessThan(1e-9);
  });

  it('shows nothing before the first record nor after the last one', () => {
    const made = slice(race.frame, [
      [1, 0, 0, 10, 0],
      [1.1, 1, 0, 10, 0],
    ]);
    expect(poseAt(race.frame, made, 0, 0.99)).toBeNull();
    expect(poseAt(race.frame, made, 0, 1)).not.toBeNull();
    expect(poseAt(race.frame, made, 0, 1.1)).toMatchObject({ row: 1, interpolated: false });
    expect(poseAt(race.frame, made, 0, 1.11)).toBeNull();
  });
});

describe('the track', () => {
  it('has its left edge on the left of the motion', () => {
    const { left, right, axis } = race.track;
    for (let i = 0; i < axis.x_m.length; i += 7) {
      const heading = axis.heading_rad[i];
      const side = (edge: { x_m: number[]; y_m: number[] }) =>
        -Math.sin(heading) * (edge.x_m[i] - axis.x_m[i]) +
        Math.cos(heading) * (edge.y_m[i] - axis.y_m[i]);
      expect(side(left)).toBeGreaterThan(3);
      expect(side(right)).toBeLessThan(-3);
      // The frame gives the same point as the node.
      const node = race.frame.point(i * race.track.step_m, side(left));
      expect(Math.hypot(node.x - left.x_m[i], node.y - left.y_m[i])).toBeLessThan(1e-3);
    }
  });

  it('is closed, whatever the lap', () => {
    const { frame } = race;
    for (const lap of [-1, 1, 5]) {
      const [a, b] = [frame.point(123.4, 2), frame.point(123.4 + lap * frame.length, 2)];
      expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeLessThan(1e-6);
    }
    const [before, after] = [frame.point(-1e-6, 3), frame.point(1e-6, 3)];
    expect(Math.hypot(before.x - after.x, before.y - after.y)).toBeLessThan(1e-4);
  });
});

describe('the camera', () => {
  const size = { width: 900, height: 500 };

  it('shows the whole track, upright and not distorted', () => {
    const { left, right } = race.track;
    const bounds = boundsOf(left, right);
    const camera = fitAll(bounds, size);
    for (const edge of [left, right]) {
      edge.x_m.forEach((x, i) => {
        const at = toScreen(camera, size, x, edge.y_m[i]);
        expect(at.x).toBeGreaterThanOrEqual(43.9);
        expect(at.x).toBeLessThanOrEqual(size.width - 43.9);
        expect(at.y).toBeGreaterThanOrEqual(43.9);
        expect(at.y).toBeLessThanOrEqual(size.height - 43.9);
      });
    }
    const [o, x, y] = [
      toScreen(camera, size, 0, 0),
      toScreen(camera, size, 10, 0),
      toScreen(camera, size, 0, 10),
    ];
    expect(x.x - o.x).toBeCloseTo(10 * camera.scale, 9);
    expect(o.y - y.y).toBeCloseTo(10 * camera.scale, 9);
  });

  it('goes back and forth between the track and the screen', () => {
    const camera = { x: 12, y: -7, scale: 3.3 };
    const at = toScreen(camera, size, 40, 25);
    const back = toTrack(camera, size, at.x, at.y);
    expect(back.x).toBeCloseTo(40, 9);
    expect(back.y).toBeCloseTo(25, 9);
  });

  it('keeps the point under the pointer while it zooms, within its limits', () => {
    const camera = { x: 12, y: -7, scale: 3.3 };
    const under = toTrack(camera, size, 100, 400);
    const closer = zoomAt(camera, size, 100, 400, 2, 1);
    const again = toTrack(closer, size, 100, 400);
    expect(closer.scale).toBeCloseTo(6.6, 9);
    expect(again.x).toBeCloseTo(under.x, 9);
    expect(again.y).toBeCloseTo(under.y, 9);
    expect(zoomAt(camera, size, 0, 0, 1e6, 1).scale).toBe(40);
    expect(zoomAt(camera, size, 0, 0, 1e-6, 1).scale).toBe(1);
  });
});
