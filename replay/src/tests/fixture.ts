/** Races read from the disk: the packages, and beside them the files that the engine wrote. */

import { existsSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { gunzipSync } from 'node:zlib';
import { openManifest, openRace, type Race } from '../data/race';
import type { Source } from '../data/source';

const ROOT = join(import.meta.dirname, '..', '..');
export const PACKAGE = join(ROOT, 'tests', 'fixtures', 'incidents', 'package');
export const EXPORT = join(ROOT, 'tests', 'fixtures', 'incidents', 'race');
/** Package written by CHRONO 0.5.0, in the version 1.0 of the format. */
export const OLD_PACKAGE = join(ROOT, 'tests', 'fixtures', 'format_1_0');
export const DEMOS = join(ROOT, 'public', 'demos');

export class DiskSource implements Source {
  constructor(
    private readonly directory: string,
    /** Files read from here instead of the disk; `null` stands for a missing file. */
    private readonly changed: Record<string, Uint8Array | null> = {},
  ) {}

  async read(path: string): Promise<Uint8Array> {
    const change = this.changed[path];
    if (change === null) throw new Error(`${path} absent`);
    return change ?? new Uint8Array(readFileSync(join(this.directory, path)));
  }
}

export async function load(directory = PACKAGE): Promise<Race> {
  const source = new DiskSource(directory);
  return openRace(source, await openManifest(source));
}

export type Row = Record<string, string>;

/** Table of an export, straight from its text. */
export function table(directory: string, name: string): Row[] {
  const path = join(directory, `${name}.csv`);
  const text = existsSync(path)
    ? readFileSync(path, 'utf-8')
    : gunzipSync(readFileSync(`${path}.gz`)).toString('utf-8');
  const [head, ...lines] = text.trimEnd().split(/\r?\n/);
  const names = head.split(',');
  return lines.map((line) => {
    const values = line.split(',');
    return Object.fromEntries(names.map((column, rank) => [column, values[rank]]));
  });
}

export const json = (directory: string, name: string) =>
  JSON.parse(readFileSync(join(directory, `${name}.json`), 'utf-8'));

/** Distance between two angles, in radians. */
export const angleBetween = (a: number, b: number): number =>
  Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)));
