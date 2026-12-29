/** Reading of the packages, and refusal of the wrong ones with a message that helps. */

import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { gzipSync, zipSync } from 'fflate';
import { describe, expect, it } from 'vitest';
import { DataError } from '../data/check';
import { decodeTable } from '../data/codec';
import { checkManifest, entriesOf, readManifest } from '../data/format';
import { PositionStore } from '../data/positions';
import { checkFiles, openManifest, openRace } from '../data/race';
import { archiveSource, folderSource } from '../data/source';
import { clockTime, fixed, gapText, lapTime, STATUS, word } from '../data/text';
import { DEMOS, DiskSource, EXPORT, json, PACKAGE } from './fixture';

const manifest = () => json(PACKAGE, 'manifest');
const bytes = (value: unknown) => new TextEncoder().encode(JSON.stringify(value));
const open = async (changed: Record<string, Uint8Array | null>) => {
  const source = new DiskSource(PACKAGE, changed);
  return openRace(source, await openManifest(source));
};

/** Package whose file `name` was edited, with the right size and SHA-256. */
async function edited(name: string, edit: (data: ReturnType<typeof json>) => void) {
  const data = json(PACKAGE, name);
  edit(data);
  const content = bytes(data);
  const hash = await crypto.subtle.digest('SHA-256', content);
  const list = manifest();
  list.files[name].bytes = content.length;
  list.files[name].sha256 = Buffer.from(hash).toString('hex');
  return open({ 'manifest.json': bytes(list), [`${name}.json`]: content });
}

const files = (root: string): [string, Uint8Array][] =>
  readdirSync(root, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name))
    .map((path) => [
      relative(root, path).replaceAll('\\', '/'),
      new Uint8Array(readFileSync(path)),
    ]);

const asFile = (path: string, content: Uint8Array): File => {
  const file = new File([content as BlobPart], path.split('/').at(-1) ?? '');
  Object.defineProperty(file, 'webkitRelativePath', { value: path });
  return file;
};

describe('a package', () => {
  it('is read from a folder and from an archive, at any depth', async () => {
    const all = files(PACKAGE);
    const folder = folderSource(all.map(([path, content]) => asFile(`mine/${path}`, content)));
    const named = (prefix: string) =>
      zipSync(Object.fromEntries(all.map(([path, content]) => [prefix + path, content])));
    const [flat, deep] = await Promise.all(
      ['', 'a/b/'].map((prefix) =>
        archiveSource(new File([named(prefix) as BlobPart], 'race.zip')),
      ),
    );
    for (const source of [folder, flat, deep]) {
      const list = await openManifest(source);
      await checkFiles(source, list);
      const race = await openRace(source, list);
      expect(race.starters.map((car) => car.number)).toEqual([3, 8, 14, 21, 27]);
      expect(race.absent.map((car) => car.number)).toEqual([40]);
    }
  });

  it.each(['sprint', 'full_race'])('that comes with the site is whole: %s', async (name) => {
    const source = new DiskSource(join(DEMOS, name));
    const list = await openManifest(source);
    await checkFiles(source, list);
    const race = await openRace(source, list);
    expect(race.starters.length).toBe(name === 'sprint' ? 8 : 20);
    expect(race.duration).toBeGreaterThan(300);
  });

  it('of a later minor version is read, and what it adds is left out', async () => {
    const later = { ...manifest(), version: '1.7.0', weather: 'sun' };
    const race = await open({ 'manifest.json': bytes(later) });
    expect(race.manifest).not.toHaveProperty('weather');
  });
});

describe('a wrong package', () => {
  it.each([
    [{ version: '2.0.0' }, /version 2\.0\.0.*versions 1\.x/],
    [{ version: '0.9.0' }, /version 0\.9\.0/],
    [{ format: 'chrono-race' }, /manifest\.json\.format : « chrono-replay » attendu/],
    [{ cars: undefined }, /manifest\.json\.cars : liste attendu, reçu absent/],
    [{ cars: [] }, /aucune voiture au départ/],
    [{ states: ['grid', 3] }, /manifest\.json\.states\[1\] : texte attendu, reçu 3/],
  ])('%j', async (change, message) => {
    const changed = { 'manifest.json': bytes({ ...manifest(), ...change }) };
    await expect(open(changed)).rejects.toThrow(message);
    await expect(open(changed)).rejects.toBeInstanceOf(DataError);
  });

  it('contradicts itself', () => {
    const check = (edit: (list: ReturnType<typeof manifest>) => void) => () => {
      const list = manifest();
      edit(list);
      checkManifest(readManifest(list, 'manifest.json'));
    };
    expect(check(() => undefined)).not.toThrow();
    expect(check((m) => (m.cars[1].id = m.cars[0].id))).toThrow(/même identifiant/);
    expect(check((m) => (m.cars[0].last_s = null))).toThrow(/fin de course inconnue/);
    expect(check((m) => (m.positions.chunk_s = 0))).toThrow(/strictement positives/);
    expect(check((m) => m.positions.chunks.pop())).toThrow(/ne couvrent pas toute la course/);
    expect(check((m) => m.positions.chunks[0].rows.pop())).toThrow(/ne correspondent pas/);
    for (const path of ['../x.bin', '/x.bin', 'https://a.b/x', 'C:\\x', 'a/../../x']) {
      expect(check((m) => (m.history.path = path))).toThrow(/chemin refusé/);
    }
  });

  it('has an altered, shortened or missing file', async () => {
    const events = readFileSync(join(PACKAGE, 'events.json'));
    const altered = new Uint8Array(events);
    altered[altered.length - 5] ^= 1;
    await expect(open({ 'events.json': altered })).rejects.toThrow(
      /events\.json : contenu modifié/,
    );
    const short = new Uint8Array(events.subarray(0, 100));
    await expect(open({ 'events.json': short })).rejects.toThrow(/fichier incomplet/);
    const missing = files(PACKAGE).filter(([path]) => path !== 'laps.json');
    const source = folderSource(missing.map(([path, content]) => asFile(`mine/${path}`, content)));
    await expect(checkFiles(source, await openManifest(source))).rejects.toThrow(
      /laps\.json : ce fichier manque/,
    );
    await expect(open({ 'manifest.json': new Uint8Array([123]) })).rejects.toThrow(
      /pas un JSON valide/,
    );
  });

  it('holds files of different races, or values that are not of their type', async () => {
    await expect(edited('events', () => undefined)).resolves.toBeDefined();
    await expect(edited('events', (e) => (e.events[3].cars = ['car99']))).rejects.toThrow(
      /Voiture inconnue.*car99/,
    );
    await expect(edited('events', (e) => (e.events[3].time_s = 1e4))).rejects.toThrow(
      /ordre du temps/,
    );
    await expect(edited('events', (e) => (e.events[3].time_s = 'now'))).rejects.toThrow(
      /events\.json\.events\[3\]\.time_s : nombre attendu, reçu "now"/,
    );
    await expect(edited('result', (r) => r.classification.pop())).rejects.toThrow(
      /toutes les voitures/,
    );
    await expect(edited('laps', (l) => l.reverse())).rejects.toThrow(/voitures partantes/);
    await expect(edited('track', (t) => t.left.x_m.pop())).rejects.toThrow(/axe et bords/);
    await expect(edited('track', (t) => (t.length_m = 10))).rejects.toThrow(/longueur/);
  });

  it('is not a package at all', async () => {
    const raw = files(EXPORT).map(([path, content]) => asFile(`outputs/${path}`, content));
    expect(() => folderSource(raw)).toThrow(/export du moteur.*chrono replay prepare/s);
    expect(() => folderSource([asFile('a/photo.png', new Uint8Array(3))])).toThrow(
      /Aucun fichier manifest\.json/,
    );
    const two = ['a/manifest.json', 'b/manifest.json'].map((path) =>
      asFile(path, new Uint8Array()),
    );
    expect(() => folderSource(two)).toThrow(/Plusieurs paquets/);
    const text = new File(['this is not a zip'], 'notes.zip');
    await expect(archiveSource(text)).rejects.toThrow(/notes\.zip : archive illisible/);
  });
});

describe('a table', () => {
  const column = { name: 'a', unit: '', scale: 10, description: '' };
  // 1.0 then 1.2, then a new group at -0.5, by hand: 10, +2, -5.
  const planes = [10, 2, 251, 0, 0, 255, 0, 0, 255, 0, 0, 255];

  it('is decoded, compressed or not', () => {
    const raw = new Uint8Array(planes);
    for (const content of [gzipSync(raw), raw]) {
      const read = decodeTable(content, [column], [2, 1], 't.bin').reader('a');
      expect([0, 1, 2].map(read)).toEqual([1, 1.2, -0.5]);
    }
  });

  it('of another size is refused before it is decompressed', () => {
    const packed = gzipSync(new Uint8Array(planes));
    expect(() => decodeTable(packed, [column], [2, 2], 't.bin')).toThrow(/16 octets attendus, 12/);
    expect(() => decodeTable(new Uint8Array(5), [column], [2, 1], 't.bin')).toThrow(/5 reçus/);
    const damaged = packed.slice();
    damaged.fill(255, 10, packed.length - 8);
    expect(() => decodeTable(damaged, [column], [2, 1], 't.bin')).toThrow(
      /t\.bin : table illisible/,
    );
  });

  it('without the column that is asked for', () => {
    const table = decodeTable(new Uint8Array(planes), [column], [2, 1], 't.bin');
    expect(() => table.reader('speed_mps')).toThrow(/colonne absente : speed_mps/);
  });
});

describe('the memory of the positions', () => {
  it('stays bounded, and keeps the slices used last', async () => {
    const list = readManifest(manifest(), 'manifest.json');
    let reads = 0;
    const disk = new DiskSource(PACKAGE);
    const source = {
      read: (path: string) => {
        reads++;
        return disk.read(path);
      },
    };
    const store = new PositionStore(source, list.positions, 3);
    expect(store.count).toBe(6);
    await Promise.all([store.load(0), store.load(0), store.load(1)]);
    expect(reads).toBe(2);
    await store.load(2);
    await store.load(0);
    await store.load(3);
    expect(store.held).toBe(3);
    // The slice 1 was the oldest one: 0 had been used since.
    expect(store.peek(5)).toBeDefined();
    expect(store.peek(35)).toBeUndefined();
    expect([store.indexAt(-1), store.indexAt(30), store.indexAt(1e9)]).toEqual([0, 1, 5]);
  });

  it('tries a failed slice again', async () => {
    const list = readManifest(manifest(), 'manifest.json');
    const disk = new DiskSource(PACKAGE);
    let broken = true;
    const source = {
      read: async (path: string) => {
        if (broken) throw new DataError('connexion perdue');
        return disk.read(path);
      },
    };
    const store = new PositionStore(source, list.positions);
    await expect(store.load(0)).rejects.toThrow('connexion perdue');
    await expect(store.series(0)).rejects.toThrow('connexion perdue');
    broken = false;
    await expect(store.load(0)).resolves.toMatchObject({ index: 0 });
    expect((await store.series(0)).time.length).toBeGreaterThan(1000);
  });

  it('lists every file once', () => {
    const paths = entriesOf(readManifest(manifest(), 'm')).map((entry) => entry.path);
    expect(new Set(paths).size).toBe(paths.length);
    expect([...paths, 'manifest.json'].sort()).toEqual(
      files(PACKAGE)
        .map(([path]) => path)
        .sort(),
    );
  });
});

describe('the texts', () => {
  it('of the times never show an instant to come', () => {
    expect(clockTime(0)).toBe('0:00,0');
    expect(clockTime(59.99)).toBe('0:59,9');
    expect(clockTime(60)).toBe('1:00,0');
    expect(clockTime(690.37)).toBe('11:30,3');
    expect(clockTime(0.1 + 0.2)).toBe('0:00,3');
    expect(clockTime(125.99, 0)).toBe('2:05');
  });

  it('of the laps and of the gaps', () => {
    expect(lapTime(57.0584)).toBe('0:57,058');
    expect(lapTime(59.9996)).toBe('1:00,000');
    expect(lapTime(null)).toBe('–');
    expect(gapText(1, 0, 0)).toBe('Leader');
    expect(gapText(2, 0, 1.2345)).toBe('+1,235');
    expect(gapText(9, 1, 80)).toBe('+1 tour');
    expect(gapText(9, 2, 160)).toBe('+2 tours');
    expect(gapText(4, 0, Number.NaN)).toBe('–');
    expect(fixed(Number.NaN, 1)).toBe('–');
    expect(word(STATUS, 'towed')).toBe('towed');
  });
});
