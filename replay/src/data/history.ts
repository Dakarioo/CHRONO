/** Provisional classification, as the engine recorded it at regular times. Never computed here. */

import { DataError } from './check';
import { decodeTable } from './codec';
import type { Manifest } from './format';

export interface Standing {
  /** Rank of the car among the starters. */
  car: number;
  position: number;
  laps: number;
  status: string;
  /** Seconds, or `NaN` when the race does not give the gap. */
  gapLeader: number;
  gapAhead: number;
  lapsDown: number;
}

export class History {
  /** Times of the records, in seconds. */
  readonly times: Float64Array;
  private readonly cars: number;
  private readonly read: Record<
    'position' | 'laps' | 'status' | 'gapLeader' | 'gapAhead' | 'lapsDown',
    (row: number) => number
  >;

  constructor(
    bytes: Uint8Array,
    entry: Manifest['history'],
    private readonly statuses: readonly string[],
    cars: number,
  ) {
    const count = entry.rows_per_car;
    const table = decodeTable(bytes, entry.columns, Array(cars).fill(count), entry.path);
    const time = table.reader('time_s');
    this.cars = cars;
    this.times = Float64Array.from({ length: count }, (_, row) => time(row));
    this.read = {
      position: table.reader('position'),
      laps: table.reader('laps'),
      status: table.reader('status'),
      gapLeader: table.reader('gap_leader_s'),
      gapAhead: table.reader('gap_ahead_s'),
      lapsDown: table.reader('laps_down'),
    };
    if (!count || this.times.some((value, rank) => rank > 0 && value < this.times[rank - 1])) {
      throw new DataError(`${entry.path} : instants absents ou dans le désordre`);
    }
  }

  /** Rank of the last record at or before a time. */
  indexAt(time: number): number {
    let low = 0;
    let high = this.times.length - 1;
    while (low < high) {
      const middle = (low + high + 1) >> 1;
      if (this.times[middle] <= time + 1e-9) low = middle;
      else high = middle - 1;
    }
    return low;
  }

  of(car: number, index: number): Standing {
    const row = car * this.times.length + index;
    const { read } = this;
    return {
      car,
      position: read.position(row),
      laps: read.laps(row),
      status: this.statuses[read.status(row)],
      gapLeader: read.gapLeader(row),
      gapAhead: read.gapAhead(row),
      lapsDown: read.lapsDown(row),
    };
  }

  /** The whole classification of a record, from the first car to the last. */
  standings(index: number): Standing[] {
    return Array.from({ length: this.cars }, (_, car) => this.of(car, index)).sort(
      (a, b) => a.position - b.position,
    );
  }

  /** Gap to the leader of one car at every record. */
  gaps(car: number): Float64Array {
    const first = car * this.times.length;
    return this.times.map((_, index) => this.read.gapLeader(first + index));
  }
}
