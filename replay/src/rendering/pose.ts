/**
 * Where to draw a car at any instant.
 *
 * At a recorded instant, the pose is the record itself. Between two records, it is a visual
 * approximation, not a simulation: the car moves along the axis of the track, at a speed that goes
 * steadily from one recorded speed to the next, and its distance to the axis changes steadily. It
 * does not cut the corners as a straight line between two points would. Compared with races recorded
 * every hundredth of a second, the largest error is 1.2 cm (scripts/replay_interpolation_study.py).
 *
 * Nothing is extrapolated: before its first record and after its last one, a car has no pose.
 */

import { rowAt, type Slice } from '../data/positions';
import type { Frame } from './frame';

export interface Pose {
  x: number;
  y: number;
  heading: number;
  /** Row of the last record, whose values the panels show. */
  row: number;
  /** Whether the pose lies between two records. */
  interpolated: boolean;
}

export function poseAt(frame: Frame, slice: Slice, car: number, time: number): Pose | null {
  const row = rowAt(slice, car, time);
  if (row < 0) return null;
  const start = slice.time(row);
  const recorded = time - start <= 1e-6;
  if (row === slice.table.starts[car + 1] - 1 || recorded) {
    // The last record of a car: it has just finished or retired, and is gone right after.
    if (!recorded) return null;
    const heading = slice.heading(row);
    return { x: slice.x(row), y: slice.y(row), heading, row, interpolated: false };
  }
  const next = row + 1;
  const share = (time - start) / (slice.time(next) - start);
  const [v0, v1] = [slice.speed(row), slice.speed(next)];
  const total = 0.5 * (v0 + v1);
  const moved = total > 1e-6 ? (v0 * share + 0.5 * (v1 - v0) * share * share) / total : share;
  const [s0, s1] = [slice.progress(row), slice.progress(next)];
  const [n0, n1] = [slice.lateral(row), slice.lateral(next)];
  const place = frame.point(s0 + moved * (s1 - s0), n0 + share * (n1 - n0));
  // What rounding leaves between the records and the axis, a millimetre, fades from one to the next:
  // the motion goes exactly through both.
  const [from, to] = [frame.point(s0, n0), frame.point(s1, n1)];
  const turn = slice.heading(next) - slice.heading(row);
  return {
    x: place.x + (1 - share) * (slice.x(row) - from.x) + share * (slice.x(next) - to.x),
    y: place.y + (1 - share) * (slice.y(row) - from.y) + share * (slice.y(next) - to.y),
    heading: slice.heading(row) + share * Math.atan2(Math.sin(turn), Math.cos(turn)),
    row,
    interpolated: true,
  };
}
