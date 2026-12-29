/**
 * Compact tables of the packages: the counterpart of `chrono/replay/codec.py`.
 *
 * A column holds whole numbers of a small unit. Each group of rows (one car) stores differences,
 * split into four planes of bytes. The sums wrap around 32 bits, as they do on the other side.
 */

import { gunzipSync } from 'fflate';
import { DataError } from './check';
import type { Column } from './format';

/** Written in place of a value that the race does not have. */
export const ABSENT = -(2 ** 31);

export class Table {
  private readonly ranks: Map<string, number>;

  constructor(
    readonly columns: readonly Column[],
    readonly whole: readonly Int32Array[],
    /** First row of each group, and the number of rows at the end. */
    readonly starts: readonly number[],
  ) {
    this.ranks = new Map(columns.map((column, rank) => [column.name, rank]));
  }

  /** Reader of one column, by row. A missing value is `NaN`. */
  reader(name: string): (row: number) => number {
    const rank = this.ranks.get(name);
    if (rank === undefined) throw new DataError(`colonne absente : ${name}`);
    const values = this.whole[rank];
    const { scale } = this.columns[rank];
    return (row) => (values[row] === ABSENT ? Number.NaN : values[row] / scale);
  }
}

export function decodeTable(
  bytes: Uint8Array,
  columns: readonly Column[],
  sizes: readonly number[],
  name: string,
): Table {
  const starts = [0];
  for (const size of sizes) starts.push(starts[starts.length - 1] + size);
  const count = starts[sizes.length];
  const raw = inflate(bytes, 4 * count * columns.length, name);
  const whole = columns.map((_, rank) => {
    const first = 4 * count * rank;
    const values = new Int32Array(count);
    for (let group = 0; group < sizes.length; group++) {
      let sum = 0;
      for (let row = starts[group]; row < starts[group + 1]; row++) {
        const at = first + row;
        const difference =
          raw[at] |
          (raw[at + count] << 8) |
          (raw[at + 2 * count] << 16) |
          (raw[at + 3 * count] << 24);
        sum = (sum + difference) | 0;
        values[row] = sum;
      }
    }
    return values;
  });
  return new Table(columns, whole, starts);
}

function inflate(bytes: Uint8Array, expected: number, name: string): Uint8Array {
  const wrong = (found: number | string) =>
    new DataError(`${name} : table illisible (${expected} octets attendus, ${found})`);
  // Some servers decompress on their own. The size tells which case it is.
  if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) {
    if (bytes.length === expected) return bytes;
    throw wrong(`${bytes.length} reçus`);
  }
  // The last four bytes hold the final size: nothing is decompressed if it is not the right one.
  const end = new DataView(bytes.buffer, bytes.byteOffset + bytes.length - 4, 4);
  if (end.getUint32(0, true) !== expected) throw wrong(`${end.getUint32(0, true)} annoncés`);
  try {
    const raw = gunzipSync(bytes);
    if (raw.length === expected) return raw;
    throw wrong(`${raw.length} reçus`);
  } catch (error) {
    throw error instanceof DataError ? error : wrong('compression abîmée');
  }
}
