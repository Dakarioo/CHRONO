/**
 * Positions of the cars, slice of time by slice of time.
 *
 * Only a bounded number of slices stays in memory. The slices hold what the engine recorded, ten
 * times per second by default; nothing here is interpolated.
 */

import { decodeTable, type Table } from './codec';
import type { Manifest } from './format';
import { readChecked, type Source } from './source';

/** Slices kept in memory: 20 min of race with the default slices, about 12 MB for 20 cars. */
export const MOST_SLICES = 40;
/** Cars whose whole race is kept, for the charts. */
const MOST_SERIES = 4;

export interface Slice {
  readonly index: number;
  readonly table: Table;
  readonly time: (row: number) => number;
  readonly x: (row: number) => number;
  readonly y: (row: number) => number;
  readonly heading: (row: number) => number;
  readonly progress: (row: number) => number;
  readonly lateral: (row: number) => number;
  readonly speed: (row: number) => number;
  readonly acceleration: (row: number) => number;
  readonly lap: (row: number) => number;
  readonly position: (row: number) => number;
  readonly state: (row: number) => number;
}

/** What the engine recorded of one car over the race. */
export interface Series {
  time: Float64Array;
  speed: Float64Array;
  acceleration: Float64Array;
  position: Float64Array;
  state: Float64Array;
}

/** Last row of a car at or before a time, or -1. The rows of a car follow the time. */
export function rowAt(slice: Slice, car: number, time: number): number {
  let low = slice.table.starts[car];
  let high = slice.table.starts[car + 1] - 1;
  if (high < low || slice.time(low) > time + 1e-9) return -1;
  while (low < high) {
    const middle = (low + high + 1) >> 1;
    if (slice.time(middle) <= time + 1e-9) low = middle;
    else high = middle - 1;
  }
  return low;
}

export class PositionStore {
  private readonly slices = new Map<number, Slice>();
  private readonly pending = new Map<number, Promise<Slice>>();
  private readonly known = new Map<number, Promise<Series>>();

  constructor(
    private readonly source: Source,
    private readonly entry: Manifest['positions'],
    private readonly capacity = MOST_SLICES,
  ) {}

  get count(): number {
    return this.entry.chunks.length;
  }

  /** Number of slices in memory. */
  get held(): number {
    return this.slices.size;
  }

  indexAt(time: number): number {
    return Math.min(this.count - 1, Math.max(0, Math.floor(time / this.entry.chunk_s + 1e-9)));
  }

  /** Slice that holds a time, if it is in memory. */
  peek(time: number): Slice | undefined {
    return this.slices.get(this.indexAt(time));
  }

  load(index: number): Promise<Slice> {
    const slice = this.slices.get(index);
    if (slice) {
      // The most recently used one goes last: the first one is the next to leave.
      this.slices.delete(index);
      this.slices.set(index, slice);
      return Promise.resolve(slice);
    }
    let loading = this.pending.get(index);
    if (!loading) {
      loading = this.fetch(index).finally(() => this.pending.delete(index));
      this.pending.set(index, loading);
    }
    return loading;
  }

  private async fetch(index: number): Promise<Slice> {
    const chunk = this.entry.chunks[index];
    const bytes = await readChecked(this.source, chunk);
    const table = decodeTable(bytes, this.entry.columns, chunk.rows, chunk.path);
    const slice: Slice = {
      index,
      table,
      time: table.reader('time_s'),
      x: table.reader('x_m'),
      y: table.reader('y_m'),
      heading: table.reader('heading_rad'),
      progress: table.reader('progress_m'),
      lateral: table.reader('lateral_offset_m'),
      speed: table.reader('speed_mps'),
      acceleration: table.reader('acceleration_mps2'),
      lap: table.reader('lap'),
      position: table.reader('position'),
      state: table.reader('state'),
    };
    this.slices.set(index, slice);
    for (const oldest of this.slices.keys()) {
      if (this.slices.size <= this.capacity) break;
      if (oldest !== index) this.slices.delete(oldest);
    }
    return slice;
  }

  /** Every record of one car, by its rank among the starters. */
  series(car: number): Promise<Series> {
    let found = this.known.get(car);
    if (!found) {
      found = this.collect(car);
      // A failure is not kept: the next call tries again.
      found.catch(() => this.known.delete(car));
    }
    this.known.delete(car);
    this.known.set(car, found);
    for (const oldest of this.known.keys()) {
      if (this.known.size <= MOST_SERIES) break;
      this.known.delete(oldest);
    }
    return found;
  }

  private async collect(car: number): Promise<Series> {
    const total = this.entry.chunks.reduce((sum, chunk) => sum + chunk.rows[car], 0);
    const make = () => new Float64Array(total);
    const [time, speed, acceleration, position, state] = [make(), make(), make(), make(), make()];
    let count = 0;
    for (let index = 0; index < this.count; index++) {
      if (!this.entry.chunks[index].rows[car]) continue;
      const slice = await this.load(index);
      const { starts } = slice.table;
      for (let row = starts[car]; row < starts[car + 1]; row++) {
        const now = slice.time(row);
        // Two slices share a row or two.
        if (count && now <= time[count - 1]) continue;
        time[count] = now;
        speed[count] = slice.speed(row);
        acceleration[count] = slice.acceleration(row);
        position[count] = slice.position(row);
        state[count] = slice.state(row);
        count++;
      }
    }
    return {
      time: time.slice(0, count),
      speed: speed.slice(0, count),
      acceleration: acceleration.slice(0, count),
      position: position.slice(0, count),
      state: state.slice(0, count),
    };
  }
}
