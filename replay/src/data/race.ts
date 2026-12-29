/** Opening of a package: every file is validated before the race is shown. */

import { Frame } from '../rendering/frame';
import { DataError, parseJson } from './check';
import {
  type Attempt,
  type Car,
  checkManifest,
  entriesOf,
  type FileEntry,
  type LapsData,
  MANIFEST,
  type Manifest,
  type RaceEvent,
  type RaceFile,
  type ResultData,
  readEvents,
  readLaps,
  readManifest,
  readRaceFile,
  readResult,
  readTrack,
  type TrackData,
} from './format';
import { History } from './history';
import { PositionStore } from './positions';
import { readChecked, type Source } from './source';

export interface Race {
  manifest: Manifest;
  track: TrackData;
  frame: Frame;
  /** Cars that took the start, in the order of the tables, and those that did not. */
  starters: Car[];
  absent: Car[];
  /** Rank among the starters, by identifier. */
  ranks: ReadonlyMap<string, number>;
  history: History;
  events: RaceEvent[];
  attempts: Attempt[];
  laps: LapsData;
  result: ResultData;
  file: RaceFile;
  positions: PositionStore;
  /** Last instant of the race, in seconds. */
  duration: number;
}

export async function openManifest(source: Source): Promise<Manifest> {
  const manifest = parseJson(await source.read(MANIFEST), MANIFEST, readManifest);
  checkManifest(manifest);
  return manifest;
}

/** Read every file once, to be sure that an imported package is whole before showing it. */
export async function checkFiles(source: Source, manifest: Manifest): Promise<void> {
  for (const entry of entriesOf(manifest)) await readChecked(source, entry);
}

export async function openRace(source: Source, manifest: Manifest): Promise<Race> {
  performance.mark('chrono:open');
  const { files } = manifest;
  const read = (entry: FileEntry) => readChecked(source, entry);
  const positions = new PositionStore(source, manifest.positions);
  const [trackBytes, raceBytes, resultBytes, eventBytes, lapBytes, historyBytes] =
    await Promise.all([
      read(files.track),
      read(files.race),
      read(files.result),
      read(files.events),
      read(files.laps),
      read(manifest.history),
      // The race can only be shown once its first positions are there.
      positions.load(0),
    ]);
  performance.mark('chrono:parse');
  const track = parseJson(trackBytes, files.track.path, readTrack);
  const { events, attempts } = parseJson(eventBytes, files.events.path, readEvents);
  const laps = parseJson(lapBytes, files.laps.path, readLaps);
  const result = parseJson(resultBytes, files.result.path, readResult);
  const starters = manifest.cars.filter((car) => car.starts);
  const race: Race = {
    manifest,
    track,
    frame: new Frame(track),
    starters,
    absent: manifest.cars.filter((car) => !car.starts),
    ranks: new Map(starters.map((car, rank) => [car.id, rank])),
    history: new History(historyBytes, manifest.history, manifest.statuses, starters.length),
    events,
    attempts,
    laps,
    result,
    file: parseJson(raceBytes, files.race.path, readRaceFile),
    positions,
    duration: manifest.race.race_time_s,
  };
  checkRace(race);
  performance.measure('chrono:parse', 'chrono:parse');
  performance.measure('chrono:open', 'chrono:open');
  return race;
}

/** The files of a package describe the same race. */
function checkRace(race: Race): void {
  const known = new Set(race.manifest.cars.map((car) => car.id));
  const unknown =
    race.events.flatMap((event) => event.cars).find((car) => !known.has(car)) ??
    race.attempts.flatMap((item) => [item.attacker, item.target]).find((car) => !known.has(car)) ??
    race.result.classification.map((line) => line.car).find((car) => !known.has(car));
  if (unknown !== undefined) {
    throw new DataError(`Voiture inconnue dans les événements ou le résultat : ${unknown}`);
  }
  if (race.result.classification.length !== race.manifest.cars.length) {
    throw new DataError('Le classement final ne contient pas toutes les voitures inscrites.');
  }
  if (race.laps.map((item) => item.car).join() !== race.starters.map((car) => car.id).join()) {
    throw new DataError('Les tours ne sont pas ceux des voitures partantes.');
  }
  if (race.events.some((event, rank) => rank && event.time_s < race.events[rank - 1].time_s)) {
    throw new DataError('Les événements ne sont pas dans l’ordre du temps.');
  }
}

export function carNamed(race: Race, id: string): Car {
  const car = race.manifest.cars.find((item) => item.id === id);
  if (!car) throw new DataError(`voiture inconnue : ${id}`);
  return car;
}
