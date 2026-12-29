/**
 * The application as a whole, with its real modules, on the race of the tests. What the screen says
 * is compared with the files that the engine wrote, not with the package.
 */

import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { zipSync } from 'fflate';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../app/App';
import { clockTime, fixed, gapText, lapTime, STATUS } from '../data/text';
import { drawnOn } from './canvas';
import { EXPORT, json, PACKAGE, type Row, table } from './fixture';

const DEMO = {
  id: 'incidents',
  name: 'Course à incidents',
  description: 'Pour les essais',
  track: 'Six coins',
  cars: 6,
  laps: 4,
  race_time_s: 163.48,
  bytes: 216000,
};

let queue: Map<number, FrameRequestCallback>;
let now: number;
let lost: Set<string>;

/** Let the browser draw `count` images, `ms` apart. */
async function images(count = 1, ms = 50): Promise<void> {
  for (let k = 0; k < count; k++) {
    await act(async () => {
      now += ms;
      const due = [...queue.values()];
      queue.clear();
      for (const callback of due) callback(now);
    });
  }
}

beforeEach(() => {
  queue = new Map();
  now = 1000;
  lost = new Set();
  let id = 0;
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
    queue.set(++id, callback);
    return id;
  });
  vi.stubGlobal('cancelAnimationFrame', (rank: number) => queue.delete(rank));
  vi.stubGlobal('fetch', async (url: URL) => {
    const path = url.pathname.replace(/^.*demos\//, '');
    if (lost.has(path)) throw new TypeError('network');
    if (path === 'index.json') return Response.json({ demos: [DEMO] });
    try {
      const file = join(PACKAGE, path.replace('incidents/', ''));
      return new Response(new Uint8Array(readFileSync(file)));
    } catch {
      return new Response('', { status: 404 });
    }
  });
});
afterEach(() => window.history.replaceState(null, '', '/'));

async function openRace(time = 0) {
  if (time) window.history.replaceState(null, '', `/?course=incidents&t=${time}`);
  const user = userEvent.setup({ delay: null });
  render(<App />);
  if (!time) await user.click(await screen.findByRole('button', { name: /Ouvrir Course à inc/ }));
  await screen.findByRole('heading', { name: 'Classement' });
  await waitFor(() => expect(screen.queryByText('Chargement des positions…')).toBeNull());
  await images(2);
  return user;
}

const history = table(EXPORT, 'classification_history');
const positions = table(EXPORT, 'positions');
const at = (rows: Row[], time: number) => {
  const times = [...new Set(rows.map((row) => Number(row.time_s)))].filter((t) => t <= time + 1e-9);
  return rows.filter((row) => Number(row.time_s) === Math.max(...times));
};
const cells = (row: HTMLElement) =>
  [...row.querySelectorAll('td')].map((cell) => cell.textContent?.trim() ?? '');
const board = () =>
  within(screen.getByRole('region', { name: 'Classement' }))
    .getAllByRole('row')
    .slice(1);
const go = async (time: number) => {
  fireEvent.change(screen.getByRole('slider'), { target: { value: String(time) } });
  await waitFor(async () => {
    await images();
    expect(screen.getByTestId('cars').dataset.time).toBe(String(time));
  });
};

describe('the first screen', () => {
  it('offers the races that come with the site', async () => {
    render(<App />);
    expect(await screen.findByText(/Six coins, 6 voitures, 4 tours, 2:43, 0,2 Mo/)).toBeVisible();
  });

  it('says why a race cannot be opened, and lets the user try again', async () => {
    lost.add('incidents/events.json');
    const user = userEvent.setup({ delay: null });
    render(<App />);
    const button = await screen.findByRole('button', { name: /Ouvrir Course à incidents/ });
    await user.click(button);
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'events.json : téléchargement impossible, vérifiez la connexion',
    );
    lost.clear();
    await user.click(button);
    expect(await screen.findByRole('heading', { name: 'Classement' })).toBeVisible();
  });

  it('says so when the list is missing, and when the address names an unknown race', async () => {
    lost.add('index.json');
    render(<App />);
    expect(await screen.findByText(/Liste des courses indisponible/)).toBeVisible();
    lost.clear();
    window.history.replaceState(null, '', '/?course=unknown');
    render(<App />);
    expect(await screen.findByText(/Aucune course fournie ne s’appelle « unknown »/)).toBeVisible();
  });

  it('checks an archive, sums it up, then opens it', async () => {
    const names = Object.values(
      json(PACKAGE, 'manifest').files as Record<string, { path: string }>,
    );
    const { history: table, positions: slices } = json(PACKAGE, 'manifest');
    const paths = ['manifest.json', table.path];
    for (const entry of [...names, ...slices.chunks]) paths.push(entry.path);
    const content = Object.fromEntries(
      paths.map((path) => [path, new Uint8Array(readFileSync(join(PACKAGE, path)))]),
    );
    const user = userEvent.setup({ delay: null });
    render(<App />);
    const input = screen.getByLabelText('Ouvrir une archive .zip');
    await user.upload(input, new File([zipSync(content) as BlobPart], 'mine.zip'));
    const summary = await screen.findByTestId('summary');
    expect(summary).toHaveTextContent('6 inscrites, dont 1 non-partante(s)');
    expect(summary).toHaveTextContent(json(EXPORT, 'race_result').digest);
    expect(summary).toHaveTextContent('SHA-256 identiques');
    await user.click(screen.getByRole('button', { name: 'Charger la course' }));
    expect(await screen.findByRole('heading', { name: 'Classement' })).toBeVisible();
    // An altered archive never reaches the race.
    await user.click(screen.getByRole('button', { name: 'Changer de course' }));
    content['laps.json'][100] ^= 1;
    await user.upload(
      screen.getByLabelText('Ouvrir une archive .zip'),
      new File([zipSync(content) as BlobPart], 'altered.zip'),
    );
    expect(await screen.findByRole('alert')).toHaveTextContent(/laps\.json : contenu modifié/);
  });
});

describe('the classification', () => {
  it.each([0, 1, 26.95, 60, 92.9, 111, 112, 135.2, 156.2, 163.48])(
    'at %s s is the one that the engine recorded',
    async (time) => {
      await openRace(time);
      const lines = at(history, time);
      expect(screen.getByTestId('standing-time')).toHaveTextContent(
        `relevé à ${clockTime(Number(lines[0].time_s), 0)}`,
      );
      const shown = board();
      expect(shown).toHaveLength(6);
      lines.forEach((line, rank) => {
        const [position, , number, , laps, gap, status] = cells(shown[rank]);
        const recorded = line.gap_leader_s === '' ? Number.NaN : Number(line.gap_leader_s);
        expect([position, `car${number.padStart(2, '0')}`, laps, status]).toEqual([
          line.position,
          line.car,
          line.laps,
          STATUS[line.status],
        ]);
        expect(gap).toBe(gapText(rank + 1, Number(line.laps_down), recorded));
      });
      expect(cells(shown[5]).at(-1)).toBe('Non-partant');
    },
  );

  it('shows the gap to the car ahead, and the places won since the grid', async () => {
    const user = await openRace(60);
    await user.selectOptions(screen.getByLabelText('Écart affiché'), 'ahead');
    const lines = at(history, 60);
    const grid = new Map(table(EXPORT, 'classification').map((row) => [row.car, Number(row.grid)]));
    board()
      .slice(1, 5)
      .forEach((row, rank) => {
        const line = lines[rank + 1];
        const [, won, , , , gap] = cells(row);
        expect(gap).toBe(`+${fixed(Number(line.gap_ahead_s), 3)}`);
        const places = (grid.get(line.car) ?? 0) - Number(line.position);
        expect(won).toBe(places > 0 ? `▲${places}` : places < 0 ? `▼${-places}` : '=');
      });
  });

  it('marks a car that has just moved up, and says how', async () => {
    await openRace(27);
    expect(screen.getByTestId('latest-change')).toHaveTextContent(
      'Dernier changement, à 0:26,2 : n° 14 prend la 3e place à n° 3, par un dépassement.',
    );
    const row = board().find((item) => item.dataset.car === 'car14');
    expect(row).toHaveClass('changed');
  });
});

describe('the map', () => {
  it('draws every car at its recorded place, with its number and its heading', async () => {
    await openRace(60);
    const canvas = screen.getByTestId<HTMLCanvasElement>('cars');
    const [x, y, scale] = (canvas.dataset.camera ?? '').split(' ').map(Number);
    const drawn = drawnOn(canvas);
    const rows = positions.filter((row) => Number(row.time_s) === 60);
    expect(rows).toHaveLength(5);
    expect(drawn.discs).toHaveLength(5);
    for (const row of rows) {
      const px = 400 + (Number(row.x_m) - x) * scale;
      const py = 300 - (Number(row.y_m) - y) * scale;
      const text = drawn.texts.find((item) => item.text === String(Number(row.car.slice(3))));
      expect(text?.x).toBeCloseTo(px, 2);
      expect(text?.y).toBeCloseTo(py + 0.5, 2);
      const body = drawn.bodies.find((item) => Math.hypot(item.x - px, item.y - py) < 0.01);
      expect(body?.angle).toBeCloseTo(-Number(row.heading_rad), 4);
    }
  });

  it('leaves out the cars that retired, and marks where', async () => {
    await openRace(130);
    const drawn = drawnOn(screen.getByTestId<HTMLCanvasElement>('cars'));
    expect(drawn.discs).toHaveLength(3);
    const last = positions.filter((row) => row.car === 'car14').at(-1);
    const [x, y, scale] = (screen.getByTestId('cars').dataset.camera ?? '').split(' ').map(Number);
    await waitFor(async () => {
      await images();
      const mark = drawn.texts.find((item) => item.text === '14');
      expect(mark?.x).toBeCloseTo(400 + (Number(last?.x_m) - x) * scale, 2);
      expect(mark?.y).toBeCloseTo(300 - (Number(last?.y_m) - y) * scale - 14, 2);
    });
  });

  it('selects the car that is clicked, follows it, and stops', async () => {
    const user = await openRace(60);
    const canvas = screen.getByTestId<HTMLCanvasElement>('cars');
    const target = drawnOn(canvas).texts.find((item) => item.text === '21');
    const point = { clientX: target?.x, clientY: target?.y, pointerId: 1 };
    fireEvent.pointerDown(canvas, point);
    fireEvent.pointerUp(canvas, point);
    await images();
    expect(screen.getByTestId('car-now')).toHaveAccessibleName('Voiture n° 21');
    await user.click(screen.getByRole('button', { name: 'Suivre la voiture' }));
    await images();
    const camera = () => (canvas.dataset.camera ?? '').split(' ').map(Number);
    const own = (time: number) =>
      positions.find((row) => row.car === 'car21' && Number(row.time_s) === time);
    expect(camera()[0]).toBeCloseTo(Number(own(60)?.x_m), 3);
    await go(61);
    expect(camera()[0]).toBeCloseTo(Number(own(61)?.x_m), 3);
    expect(camera()[1]).toBeCloseTo(Number(own(61)?.y_m), 3);
    // Moving the map by hand stops the following.
    fireEvent.pointerDown(canvas, point);
    fireEvent.pointerMove(canvas, { ...point, clientX: 500 });
    fireEvent.pointerUp(canvas, { ...point, clientX: 500 });
    await images();
    const still = camera();
    await go(62);
    expect(camera()).toEqual(still);
    await user.click(screen.getByRole('button', { name: 'Vue générale' }));
    await images();
    expect(camera()[2]).toBeLessThan(still[2]);
  });
});

describe('the playback', () => {
  it('moves the clock, the map and the classification together', async () => {
    const user = await openRace();
    await user.click(screen.getByRole('button', { name: 'Lecture' }));
    await images(101, 100);
    const time = Number(screen.getByTestId('cars').dataset.time);
    expect(time).toBeGreaterThan(9.9);
    expect(time).toBeLessThan(10.3);
    expect(screen.getByTestId('time')).toHaveTextContent(clockTime(time));
    expect(screen.getByTestId('standing-time')).toHaveTextContent('relevé à 0:10');
    await user.click(screen.getByRole('button', { name: 'Pause' }));
    await images(20, 100);
    expect(Number(screen.getByTestId('cars').dataset.time)).toBe(time);
    await user.click(screen.getByRole('button', { name: '8×' }));
    await user.click(screen.getByRole('button', { name: 'Lecture' }));
    await images(10, 100);
    expect(Number(screen.getByTestId('cars').dataset.time)).toBeCloseTo(time + 8, 6);
  });

  it('says whether the positions are recorded or interpolated', async () => {
    const user = await openRace(60);
    expect(screen.getByTestId('precision')).toHaveTextContent('Positions relevées par le moteur');
    await go(60.05);
    expect(screen.getByTestId('precision')).toHaveTextContent('positions interpolées');
    await user.click(screen.getByRole('button', { name: 'Relevé suivant' }));
    await images();
    expect(screen.getByTestId('precision')).toHaveTextContent('Positions relevées');
    expect(screen.getByTestId('time')).toHaveTextContent('1:00,1');
  });

  it('stops with a message when positions cannot be read', async () => {
    lost.add('incidents/positions/0004.bin');
    await openRace();
    fireEvent.change(screen.getByRole('slider'), { target: { value: '130' } });
    await waitFor(async () => {
      await images();
      const [banner] = screen.getAllByRole('alert');
      expect(banner).toHaveTextContent(/Lecture arrêtée.*0004\.bin/);
    });
    // The connection is back: moving again is enough.
    lost.clear();
    await go(131);
    await waitFor(() => expect(screen.queryByText(/Lecture arrêtée/)).toBeNull());
  });
});

describe('the selected car', () => {
  it.each([12.3, 60, 99.9])('shows its last record at %s s', async (time) => {
    const user = await openRace(time);
    await user.click(screen.getByRole('button', { name: 'Sélectionner la voiture n° 27' }));
    await images();
    const row = positions.find((item) => item.car === 'car27' && Number(item.time_s) === time);
    const now = screen.getByTestId('car-now');
    await waitFor(() =>
      expect(now).toHaveTextContent(`Vitesse${fixed(Number(row?.speed_mps) * 3.6, 1)} km/h`),
    );
    expect(now).toHaveTextContent(`Accélération${fixed(Number(row?.acceleration_mps2), 1)} m/s²`);
    expect(now).toHaveTextContent(`Tour${row?.lap} sur 4`);
    expect(now).toHaveTextContent(`Relevé du moteur à ${fixed(time, 1)} s.`);
  });

  it('keeps its last values once it has retired', async () => {
    const user = await openRace(130);
    await user.click(screen.getByRole('button', { name: 'Sélectionner la voiture n° 14' }));
    const last = positions.filter((row) => row.car === 'car14').at(-1);
    await waitFor(() =>
      expect(screen.getByTestId('car-now')).toHaveTextContent(
        `Vitesse${fixed(Number(last?.speed_mps) * 3.6, 1)} km/h`,
      ),
    );
    expect(screen.getByTestId('car-now')).toHaveTextContent('Abandon');
  });

  it('shows its main events at their time, and goes there', async () => {
    const user = await openRace(130);
    await user.click(screen.getByRole('button', { name: 'Sélectionner la voiture n° 27' }));
    await user.click(await screen.findByRole('button', { name: 'Course' }));
    const strip = await screen.findByTestId('main-events');
    const main = ['overtake', 'overtake_failed', 'off_track', 'best_lap', 'finish'];
    const expected = json(EXPORT, 'race_events').events.filter(
      ({ type, cars }: { type: string; cars: string[] }) =>
        main.includes(type) &&
        (cars[0] === 'car27' || (type === 'overtake' && cars[1] === 'car27')),
    );
    expect(expected.length).toBeGreaterThan(2);
    const marks = [...strip.querySelectorAll<SVGPathElement>('[data-event]')];
    expect(marks.map((mark) => mark.dataset.event)).toEqual(
      expected.map(({ id }: { id: number }) => String(id)),
    );
    const duration = json(EXPORT, 'race_result').race_time_s;
    marks.forEach((mark, rank) => {
      const place = Number.parseFloat(mark.parentElement?.getAttribute('x') ?? '');
      expect(place).toBeCloseTo((100 * expected[rank].time_s) / duration, 6);
    });
    await user.click(marks[1]);
    await images();
    expect(screen.getByTestId('time')).toHaveTextContent(clockTime(expected[1].time_s));
  });

  it('is compared with another one, lap by lap', async () => {
    const user = await openRace(130);
    const choose = async (list: string, car: RegExp) => {
      const select = screen.getByRole('combobox', { name: list });
      await user.selectOptions(select, within(select).getByRole('option', { name: car }));
    };
    await choose('Voiture', /^n° 21,/);
    await choose('Comparer à', /^n° 27,/);
    const laps = json(PACKAGE, 'laps');
    const time = (car: string, lap: number) =>
      laps.find((item: { car: string }) => item.car === car).laps[lap - 1].lap_time_s;
    const region = screen.getByRole('region', { name: 'Tours terminés' });
    const second = within(region).getAllByRole('row')[2];
    const [own, other] = [time('car21', 2), time('car27', 2)];
    expect(cells(second).slice(0, 4)).toEqual([
      '2',
      lapTime(own),
      lapTime(other),
      `−${fixed(own - other, 3)}`,
    ]);
    expect(await screen.findAllByText('n° 27', { selector: '.readout span' })).not.toHaveLength(0);
  });
});

describe('the events', () => {
  it('are listed, filtered, and lead to their time and their car', async () => {
    const user = await openRace(60);
    await user.click(screen.getByRole('tab', { name: 'Événements' }));
    const told = json(EXPORT, 'race_events').events as {
      id: number;
      type: string;
      cars: string[];
    }[];
    expect(screen.getByTestId('event-count')).toHaveTextContent(
      `${told.length} événements affichés sur ${told.length}`,
    );
    for (const name of ['Départ', 'Dépassements', 'Changements de place', 'Tours', 'Arrivée']) {
      await user.click(screen.getByRole('checkbox', { name }));
    }
    const shown = [...document.querySelectorAll<HTMLElement>('[data-event]')];
    const wanted = told.filter((event) =>
      ['safety', 'contact', 'off_track', 'retirement'].includes(event.type),
    );
    expect(shown.map((row) => Number(row.dataset.event))).toEqual(wanted.map((event) => event.id));
    expect(shown[0]).toHaveTextContent(/1:49,8.*Sortie de piste.*n° 8/);
    expect(shown[1]).toHaveTextContent(/n° 8 abandonne.*perd le contrôle|n° 8/);
    await user.click(within(shown[0]).getByRole('button'));
    await images();
    expect(screen.getByTestId('time')).toHaveTextContent('1:49,8');
    expect(board().find((row) => row.dataset.car === 'car08')).toHaveClass('selected');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Voiture' }), 'n° 14');
    expect(document.querySelectorAll('[data-event]')).toHaveLength(1);
  });

  it('of an overtake can be watched again, as often as wanted', async () => {
    const user = await openRace(130);
    await user.click(screen.getByRole('tab', { name: 'Dépassements' }));
    expect(document.querySelectorAll('[data-attempt]')).toHaveLength(5);
    await user.click(
      within(document.querySelector('[data-attempt="3"]') as HTMLElement).getByRole('button'),
    );
    await images();
    const [attempt] = json(EXPORT, 'race_result').attempts.filter(
      (a: { id: number }) => a.id === 3,
    );
    const time = () => Number(screen.getByTestId('cars').dataset.time);
    expect(time()).toBeCloseTo(attempt.started_s - 4, 0);
    expect(screen.getByTestId('watch-phase')).toHaveTextContent('La tentative commence à 0:46,8');
    await images(50, 100);
    expect(screen.getByTestId('watch-phase')).toHaveTextContent('Tentative en cours');
    await images(80, 100);
    expect(screen.getByTestId('watch-phase')).toHaveTextContent('Réussie : voiture entière devant');
    // It stops three seconds after the end, and starts again.
    expect(time()).toBeCloseTo(attempt.ended_s + 3, 6);
    await images(20, 100);
    expect(time()).toBeCloseTo(attempt.ended_s + 3, 6);
    await user.click(screen.getByRole('button', { name: 'Relire' }));
    await images();
    expect(time()).toBeLessThan(attempt.started_s);
    await user.click(screen.getByRole('button', { name: 'En boucle' }));
    await images(130, 100);
    expect(screen.getByRole('button', { name: 'Pause' })).toBeVisible();
    expect(time()).toBeLessThan(attempt.ended_s + 3);
    await user.click(screen.getByRole('button', { name: 'Fermer la relecture' }));
    expect(screen.queryByTestId('watch')).toBeNull();
  });
});

describe('the results and the moments', () => {
  it('show the final classification of the engine', async () => {
    const user = await openRace(60);
    await user.click(screen.getByRole('button', { name: 'Résultats' }));
    const rows = within(screen.getByTestId('final')).getAllByRole('row').slice(1);
    const wanted = table(EXPORT, 'classification');
    expect(rows).toHaveLength(6);
    wanted.forEach((line, rank) => {
      const shown = cells(rows[rank]);
      expect(shown[0]).toBe(line.position || '–');
      expect(shown[1]).toBe(line.number);
      expect(shown[4]).toBe(line.grid || '–');
      expect(shown[5]).toBe(line.laps);
      expect(shown[6]).toBe(lapTime(line.total_time_s ? Number(line.total_time_s) : null));
      expect(shown[8]).toBe(
        line.best_lap_s ? `${lapTime(Number(line.best_lap_s))} tour ${line.best_lap}` : '–',
      );
      expect(shown[9]).toBe(line.overtakes);
      expect(shown[11]).toBe(STATUS[line.status]);
    });
    expect(screen.getByText('5 sur 5')).toBeVisible();
    expect(screen.getByText('Cette course ne prédit aucune course réelle.')).toBeVisible();
    // Incidents are part of the story.
    const story = screen.getByRole('region', { name: 'Événements principaux' });
    expect(within(story).getAllByText(/abandon/i).length).toBeGreaterThanOrEqual(2);
    await user.click(screen.getByRole('button', { name: 'Revenir à la course' }));
    expect(screen.queryByTestId('final')).toBeNull();
  });

  it('compare several instants', async () => {
    const user = await openRace(60);
    await user.click(screen.getByRole('tab', { name: 'Moments' }));
    const keep = screen.getByRole('button', { name: 'Garder cet instant' });
    await user.click(keep);
    await go(130);
    await user.click(keep);
    const panel = screen.getByRole('tabpanel');
    const rows = within(panel).getAllByRole('row').slice(1);
    const [before, after] = [at(history, 60), at(history, 130)];
    after.forEach((line, rank) => {
      const [first, second] = cells(rows[rank]);
      const then = before.find((item) => item.car === line.car);
      expect(first.startsWith(then?.position ?? '?')).toBe(true);
      expect(second.startsWith(line.position)).toBe(true);
    });
    await user.click(within(panel).getByRole('button', { name: 'Aller à 1:00,0' }));
    await images();
    expect(screen.getByTestId('time')).toHaveTextContent('1:00,0');
  });
});
