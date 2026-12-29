/**
 * Axis of the track: from a distance along it and a distance to it, to a point of the plane.
 *
 * The coordinates are those of the engine: metres, X to the right, Y upwards, angles from the X axis
 * towards the Y axis. The nodes come from the package. Between two of them, the cubic curve is the
 * one of `chrono/multicar/frame.py`, so a recorded position is found again within a millimetre.
 */

import { DataError } from '../data/check';
import type { TrackData } from '../data/format';

export interface Point {
  x: number;
  y: number;
}

export class Frame {
  readonly length: number;
  private readonly step: number;
  private readonly x: Float64Array;
  private readonly y: Float64Array;
  private readonly heading: Float64Array;

  constructor(track: TrackData) {
    const { x_m, y_m, heading_rad } = track.axis;
    const count = x_m.length;
    const sizes = [
      y_m,
      heading_rad,
      track.left.x_m,
      track.left.y_m,
      track.right.x_m,
      track.right.y_m,
    ];
    if (count < 3 || sizes.some((values) => values.length !== count)) {
      throw new DataError('Circuit : axe et bords incomplets.');
    }
    if (Math.abs(count * track.step_m - track.length_m) > 1e-3) {
      throw new DataError('Circuit : la longueur ne correspond pas à l’axe.');
    }
    this.length = track.length_m;
    this.step = track.length_m / count;
    // The first node again, one lap later: the heading then holds a whole number of turns more.
    const turns = Math.round((heading_rad[count - 1] - heading_rad[0]) / (2 * Math.PI));
    this.x = Float64Array.from([...x_m, x_m[0]]);
    this.y = Float64Array.from([...y_m, y_m[0]]);
    this.heading = Float64Array.from([...heading_rad, heading_rad[0] + 2 * Math.PI * turns]);
  }

  /** Point at a distance along the axis, laps included, and at a distance to its left. */
  point(progress: number, lateral: number): Point {
    const place = (((progress % this.length) + this.length) % this.length) / this.step;
    const i = Math.min(Math.floor(place), this.x.length - 2);
    const r = place - i;
    const [r2, r3] = [r * r, r * r * r];
    const [a, b] = [2 * r3 - 3 * r2 + 1, 3 * r2 - 2 * r3];
    const [c, d] = [this.step * (r3 - 2 * r2 + r), this.step * (r3 - r2)];
    const [from, to] = [this.heading[i], this.heading[i + 1]];
    const heading = from + r * (to - from);
    return {
      x:
        a * this.x[i] +
        b * this.x[i + 1] +
        c * Math.cos(from) +
        d * Math.cos(to) -
        lateral * Math.sin(heading),
      y:
        a * this.y[i] +
        b * this.y[i + 1] +
        c * Math.sin(from) +
        d * Math.sin(to) +
        lateral * Math.cos(heading),
    };
  }
}
