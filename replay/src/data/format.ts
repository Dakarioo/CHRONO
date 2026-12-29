/** The package format `chrono-replay` 1.x, as described in docs/REPLAY_FORMAT.md. */

import {
  anything,
  bool,
  constant,
  count,
  DataError,
  dictionary,
  list,
  nullable,
  num,
  optional,
  type Read,
  record,
  str,
} from './check';

export const FORMAT = 'chrono-replay';
export const SUPPORTED_MAJOR = '1';
export const MANIFEST = 'manifest.json';

const file = record({ path: str, bytes: count, sha256: str });
const column = record({ name: str, unit: str, scale: num, description: str });

const car = record({
  id: str,
  number: count,
  driver: record({ id: str, name: str, description: str }),
  vehicle: record({ id: str, name: str, description: str, length_m: num, width_m: num }),
  grid: nullable(count),
  starts: bool,
  reaction_s: nullable(num),
  retires_after: nullable(num),
  last_s: nullable(num),
});

export const readManifest = record({
  format: constant(FORMAT),
  version: str,
  chrono_version: str,
  race: record({
    race_id: str,
    digest: str,
    name: str,
    seed: count,
    laps: count,
    race_time_s: num,
    chrono_version: str,
    race_model_version: str,
    physics_model_version: str,
    sampling_s: num,
    history_s: num,
    time_step_s: num,
  }),
  track: record({ id: str, name: str, length_m: num }),
  cars: list(car),
  states: list(str),
  statuses: list(str),
  files: record({ track: file, race: file, result: file, events: file, laps: file }),
  history: record({
    path: str,
    bytes: count,
    sha256: str,
    rows_per_car: count,
    columns: list(column),
  }),
  positions: record({
    chunk_s: num,
    columns: list(column),
    chunks: list(record({ path: str, bytes: count, sha256: str, rows: list(count) })),
  }),
});

const coordinates = record({ x_m: list(num), y_m: list(num) });
const point = list(num);

export const readTrack = record({
  id: str,
  name: str,
  description: str,
  length_m: num,
  step_m: num,
  axis: record({ x_m: list(num), y_m: list(num), heading_rad: list(num) }),
  left: coordinates,
  right: coordinates,
  start_line: list(point),
  sectors_origin: str,
  sectors: list(record({ number: count, start_m: num, end_m: num, line: list(point) })),
  corners_origin: str,
  corners: list(
    record({
      number: count,
      name: str,
      direction: str,
      start_m: num,
      apex_m: num,
      end_m: num,
      radius_m: num,
      angle_deg: num,
      apex: list(point),
    }),
  ),
  grid: list(record({ car: str, position: count, x_m: num, y_m: num, heading_rad: num })),
});

const event = record({
  id: count,
  type: str,
  time_s: num,
  lap: nullable(count),
  position: nullable(count),
  place_m: nullable(num),
  cars: list(str),
  data: anything,
});

const attempt = record({
  id: count,
  attacker: str,
  target: str,
  kind: str,
  side: str,
  /** Number on the map since the version 1.1, rank of the braking zone before: see `aimedCorner`. */
  corner: count,
  braking_zone: optional(count),
  lapping: bool,
  started_s: num,
  start_gap_m: num,
  attacker_speed_mps: num,
  target_speed_mps: num,
  foreseen_lead_m: num,
  level_s: nullable(num),
  ended_s: nullable(num),
  outcome: nullable(str),
  reason: nullable(str),
});

export const readEvents = record({
  events: list(event),
  attempts: list(attempt),
  contacts: list(record({ cars: list(str), started_s: num, ended_s: num, depth_m: num })),
});

const classified = record({
  position: nullable(count),
  car: str,
  number: count,
  driver: str,
  vehicle: str,
  grid: nullable(count),
  status: str,
  laps: count,
  total_time_s: nullable(num),
  gap_s: nullable(num),
  laps_down: count,
  best_lap_s: nullable(num),
  best_lap: nullable(count),
  overtakes: count,
  lapped_cars_passed: count,
  attempts: count,
});

export const readResult = record({
  race_time_s: num,
  classification: list(classified),
  statistics: record({
    starters: count,
    finished: count,
    retired: count,
    attempts: dictionary(count),
    lapping_attempts: count,
    position_changes: dictionary(count),
    safety_braking: count,
    off_track: count,
    contacts: count,
    closest_m: nullable(num),
  }),
});

const mistake = { corner: count, kind: str, distance_m: num, value: num };

export const readLaps = list(
  record({
    car: str,
    laps: list(
      record({
        lap: count,
        lap_time_s: num,
        end_s: num,
        sectors_s: list(num),
        valid: nullable(bool),
        errors: list(record(mistake)),
        traffic: record({
          kind: str,
          behind_s: num,
          held_s: num,
          slipstream_s: num,
          aside_s: num,
        }),
      }),
    ),
    unfinished_lap_errors: list(record({ lap: count, ...mistake })),
  }),
);

/** What the viewer shows of the race file. The file itself holds much more. */
export const readRaceFile = record({
  settings: record({
    overtaking: bool,
    slipstream: record({ enabled: bool, reduction: num, core_m: num, length_m: num }),
    rules: record({ classified_share: num, flag_for_all: bool }),
  }),
});

export type Manifest = Read<typeof readManifest>;
export type FileEntry = Read<typeof file>;
export type Column = Read<typeof column>;
export type Car = Read<typeof car>;
export type TrackData = Read<typeof readTrack>;
export type RaceEvent = Read<typeof event>;
export type Attempt = Read<typeof attempt>;
export type EventsData = Read<typeof readEvents>;
export type Classified = Read<typeof classified>;
export type ResultData = Read<typeof readResult>;
export type LapsData = Read<typeof readLaps>;
export type Lap = LapsData[number]['laps'][number];
export type RaceFile = Read<typeof readRaceFile>;

/** Refuse a manifest whose parts contradict one another, before reading anything else. */
export function checkManifest(manifest: Manifest): void {
  const major = manifest.version.split('.')[0];
  if (major !== SUPPORTED_MAJOR) {
    throw new DataError(
      `Ce paquet est en version ${manifest.version}. Ce lecteur lit les versions ` +
        `${SUPPORTED_MAJOR}.x : préparez-le de nouveau avec « chrono replay prepare ».`,
    );
  }
  const starters = manifest.cars.filter((item) => item.starts);
  const { chunks, chunk_s } = manifest.positions;
  if (!starters.length) throw new DataError(`${MANIFEST} : aucune voiture au départ`);
  if (new Set(manifest.cars.map((item) => item.id)).size !== manifest.cars.length) {
    throw new DataError(`${MANIFEST} : deux voitures portent le même identifiant`);
  }
  if (starters.some((item) => item.last_s === null)) {
    throw new DataError(`${MANIFEST} : fin de course inconnue pour une voiture partante`);
  }
  if (!(chunk_s > 0) || !(manifest.race.sampling_s > 0) || !(manifest.track.length_m > 0)) {
    throw new DataError(`${MANIFEST} : durées et longueurs strictement positives attendues`);
  }
  if (!chunks.length || chunks.length * chunk_s < manifest.race.race_time_s - 1e-6) {
    throw new DataError(`${MANIFEST} : les positions ne couvrent pas toute la course`);
  }
  if (chunks.some((chunk) => chunk.rows.length !== starters.length)) {
    throw new DataError(`${MANIFEST} : positions et voitures partantes ne correspondent pas`);
  }
  for (const entry of entriesOf(manifest)) {
    if (/^\/|^[a-z]+:|\\|(^|\/)\.\.(\/|$)/i.test(entry.path)) {
      throw new DataError(`${MANIFEST} : chemin refusé : ${entry.path}`);
    }
  }
}

/** Every file of the package, the manifest aside. */
export function entriesOf(manifest: Manifest): FileEntry[] {
  return [...Object.values(manifest.files), manifest.history, ...manifest.positions.chunks];
}
