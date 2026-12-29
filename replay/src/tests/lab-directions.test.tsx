/**
 * The laboratory as a whole. Every direction shows the same facts as the others and as the files
 * that the engine wrote; changing the direction or the screen touches neither the time, nor the
 * choices, nor the data.
 */

import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Race } from '../data/race';
import { clockTime, fixed, gapText, lapTime, STATUS } from '../data/text';
import { outcomeText, reasonText } from '../events/describe';
import { DIRECTIONS } from '../identity-lab/directions';
import { Bench, LAB_RACE, Lab } from '../identity-lab/Lab';
import { DIRECTION_IDS, SCREENS } from '../identity-lab/state';
import { DEMOS, EXPORT, json, load, type Row, table } from './fixture';

let queue: Map<number, FrameRequestCallback>;
let now: number;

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
  let id = 0;
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
    queue.set(++id, callback);
    return id;
  });
  vi.stubGlobal('cancelAnimationFrame', (rank: number) => queue.delete(rank));
});
afterEach(() => window.history.replaceState(null, '', '/'));

let race: Race;
async function open(search: string) {
  race ??= await load();
  window.history.replaceState(null, '', `/identity-lab.html?${search}`);
  const user = userEvent.setup({ delay: null });
  render(<Bench race={race} />);
  await images(3);
  return user;
}

const stage = (rank = 0) => document.querySelectorAll<HTMLElement>('.stage')[rank];
const text = (element: Element | null | undefined) =>
  element?.textContent?.replace(/\s+/g, ' ').trim() ?? null;
/** Value of a cell, without its unit: a direction may write it beside or below. */
const valueIn = (element: Element | null) => text(element)?.replace(/ (m|s|km\/h)$/, '') ?? null;
const cell = (name: string, root: ParentNode = stage()) =>
  valueIn(root.querySelector(`[data-cell="${name}"]`));
const rowsOf = (names: string[], root: ParentNode = stage()) =>
  [...root.querySelectorAll('tr[data-car]')].map((row) => names.map((name) => cell(name, row)));
const facts = (id: string) =>
  [...stage().querySelectorAll(`[data-testid="${id}"] li`)].map((item) => [
    text(item.querySelector('time')),
    cell('fact', item),
  ]);
const clockOf = (rank = 0) => cell('clock', stage(rank));
const canvas = (rank = 0) => within(stage(rank)).getByTestId('lab-cars').dataset;

const history = table(EXPORT, 'classification_history');
const recorded = table(EXPORT, 'positions');
const at = (rows: Row[], time: number) => {
  const times = [...new Set(rows.map((row) => Number(row.time_s)))].filter((t) => t <= time + 1e-9);
  return rows.filter((row) => Number(row.time_s) === Math.max(...times));
};
const number = (id: string) => String(Number(id.replace('car', '')));

describe.each(DIRECTIONS.map((item) => [item.id, item.name] as const))('%s', (direction) => {
  it.each([0, 26.95, 92.9, 135.2, 163.48])('gives the race of the engine at %s s', async (time) => {
    await open(`direction=${direction}&ecran=course&t=${time}&voiture=3`);
    expect(clockOf()).toBe(clockTime(time));
    expect(Number(canvas().time)).toBe(time);
    expect(canvas().cars).toBe(String(at(recorded, time).length));
    const lines = at(history, time);
    const shown = rowsOf(['position', 'number', 'gap', 'status']);
    expect(shown).toHaveLength(race.starters.length);
    lines.forEach((line, rank) => {
      const gap = line.gap_leader_s === '' ? Number.NaN : Number(line.gap_leader_s);
      expect(shown[rank]).toEqual([
        line.position,
        number(line.car),
        gapText(rank + 1, Number(line.laps_down), gap),
        STATUS[line.status],
      ]);
    });
    const car = at(recorded, time).find((row) => row.car === 'car03');
    const panel = screen.getByTestId('lab-car');
    expect(cell('number', panel)).toBe('3');
    expect(cell('speed', panel)).toBe(car ? fixed(3.6 * Number(car.speed_mps), 1) : '–');
    expect(cell('position', panel)).toBe(lines.find((line) => line.car === 'car03')?.position);
  });

  it('gives an attempt of the engine', async () => {
    const [attempt] = json(EXPORT, 'race_result').attempts;
    await open(
      `direction=${direction}&ecran=depassement&tentative=${attempt.id}&t=${attempt.started_s}`,
    );
    await waitFor(() => expect(cell('attacker')).toBe(number(attempt.attacker)));
    expect(cell('target')).toBe(number(attempt.target));
    expect(cell('started')).toBe(clockTime(attempt.started_s));
    expect(cell('start-gap')).toBe(fixed(attempt.start_gap_m, 1));
    expect(cell('attacker-speed')).toBe(fixed(3.6 * attempt.attacker_speed_mps, 1));
    expect(cell('target-speed')).toBe(fixed(3.6 * attempt.target_speed_mps, 1));
    expect(cell('lasted')).toBe(fixed(attempt.ended_s - attempt.started_s, 1));
  });

  it('gives the outcome of an attempt when it is over, not before', async () => {
    race ??= await load();
    const over = race.attempts.filter((item) => item.ended_s !== null);
    expect(over).not.toHaveLength(0);
    for (const attempt of over.slice(0, 2)) {
      const at = (time: number) =>
        open(`direction=${direction}&ecran=depassement&tentative=${attempt.id}&t=${time}`);
      await at((attempt.ended_s ?? 0) - 0.1);
      expect(cell('outcome')).toBe('connue à la fin');
      cleanup();
      await at(attempt.ended_s ?? 0);
      expect(cell('outcome')).toBe(`${outcomeText(attempt)}, ${reasonText(attempt.reason)}`);
      cleanup();
    }
  });

  it('gives the result of the engine', async () => {
    await open(`direction=${direction}&ecran=resultats&t=30`);
    const names = ['position', 'number', 'laps', 'time', 'best', 'status'];
    expect(rowsOf(names, screen.getByTestId('lab-final'))).toEqual(
      table(EXPORT, 'classification').map((row) => [
        row.position || '–',
        row.number,
        row.laps,
        lapTime(row.total_time_s ? Number(row.total_time_s) : null),
        lapTime(row.best_lap_s ? Number(row.best_lap_s) : null),
        STATUS[row.status],
      ]),
    );
    const { statistics } = json(EXPORT, 'race_result');
    expect(cell('figure-overtakes')).toBe(String(statistics.attempts.success ?? 0));
    expect(cell('figure-retired')).toBe(String(statistics.retired));
    expect(cell('figure-off')).toBe(String(statistics.off_track));
  });

  it('plays at the chosen speed, stops, and goes on', async () => {
    const user = await open(`direction=${direction}&ecran=course&t=40`);
    const time = () => Number(canvas().time);
    await user.selectOptions(screen.getByLabelText('Vitesse de lecture'), '4');
    await user.click(screen.getByRole('button', { name: 'Lecture' }));
    await images(1);
    const before = time();
    await images(10);
    // Ten images of 50 ms, four times as fast.
    expect(time() - before).toBeCloseTo(2, 6);
    await user.click(screen.getByRole('button', { name: 'Pause' }));
    const stopped = time();
    await images(5);
    expect(time()).toBe(stopped);
    await user.click(screen.getByRole('button', { name: 'Reculer de 5 s' }));
    await images(1);
    expect(time()).toBeCloseTo(stopped - 5, 6);
  });

  it('gives a line, and no choice, to a car that did not start', async () => {
    await open(`direction=${direction}&ecran=resultats&voiture=21`);
    const absent = race.result.classification.filter((line) => !race.ranks.has(line.car));
    expect(absent).toHaveLength(1);
    const final = within(screen.getByTestId('lab-final'));
    const button = final.getByRole('button', { name: new RegExp(`n° ${absent[0].number}$`) });
    expect(button).toBeDisabled();
    expect(button.closest('tr')).toHaveTextContent('Non-partant');
  });

  it('says on every screen that the race is simulated', async () => {
    for (const { id } of SCREENS) {
      await open(`direction=${direction}&ecran=${id}`);
      expect(stage()).toHaveTextContent('Course simulée');
      expect(stage()).toHaveTextContent('CHRONO');
      cleanup();
    }
  });
});

describe('the four directions', () => {
  const [, tried] = json(EXPORT, 'race_result').attempts;
  // While the attempt lasts: the gap between the two cars is then on the screen.
  const during = Math.round(5 * (tried.started_s + tried.ended_s)) / 10;

  it.each(SCREENS.map((item) => [item.id, item.name] as const))(
    'show the same facts on the screen %s',
    async (id) => {
      const user = await open(`ecran=${id}&t=${during}&voiture=21&tentative=${tried.id}`);
      const seen = [];
      for (const direction of DIRECTIONS) {
        await user.click(screen.getByRole('button', { name: new RegExp(direction.name) }));
        await images(2);
        expect(stage().dataset.direction).toBe(direction.id);
        const cells = new Map<string, string | null>();
        for (const element of stage().querySelectorAll<HTMLElement>('[data-cell]')) {
          if (element.closest('tr[data-car], li')) continue;
          // The lap of the race and the one of the car have the same name.
          const owner = element.closest('[data-testid="lab-car"]') ? 'car' : 'race';
          cells.set(`${owner} ${element.dataset.cell}`, valueIn(element));
        }
        seen.push({
          cells: Object.fromEntries([...cells].sort(([a], [b]) => (a < b ? -1 : 1))),
          rows: rowsOf(['position', 'number', 'driver', 'gap', 'status']),
          told: [facts('lab-facts'), facts('lab-story')],
        });
      }
      expect(Object.keys(seen[0].cells).length).toBeGreaterThan(5);
      for (const other of seen.slice(1)) {
        expect(other.rows).toEqual(seen[0].rows);
        expect(other.told).toEqual(seen[0].told);
        expect(other.cells).toEqual(seen[0].cells);
      }
    },
  );

  it('are changed without moving the clock, the choices or the data', async () => {
    race ??= await load();
    const loads = vi.spyOn(race.positions, 'load');
    const records = structuredClone(race.result);
    const user = await open('direction=mur&ecran=course&t=60&voiture=21');
    await user.keyboard(' ');
    await images(10);
    const reached = Number(canvas().time);
    expect(reached).toBeGreaterThan(60);
    loads.mockClear();
    const times = [reached];
    for (const key of ['2', '3', '4', '1']) {
      fireEvent.keyDown(document.body, { key, code: `Digit${key}` });
      await images(1);
      expect(stage().dataset.direction).toBe(DIRECTION_IDS[Number(key) - 1]);
      times.push(Number(canvas().time));
      expect(cell('number', screen.getByTestId('lab-car'))).toBe('21');
      expect(within(stage()).getByRole('button', { name: 'Pause' })).toBeVisible();
    }
    // One image of 50 ms at each change: the race went on, at its own pace.
    for (let k = 1; k < times.length; k++) expect(times[k] - times[k - 1]).toBeCloseTo(0.05, 6);
    expect(loads).not.toHaveBeenCalled();
    expect(race.result).toEqual(records);
    loads.mockRestore();
  });

  it('are compared side by side, on one clock', async () => {
    const user = await open('direction=planche&ecran=course&t=60&voiture=3');
    await user.selectOptions(screen.getByLabelText('Comparer à'), 'affiche');
    await images(2);
    expect([stage(0), stage(1)].map((item) => item.dataset.direction)).toEqual([
      'planche',
      'affiche',
    ]);
    fireEvent.click(within(stage(1)).getByRole('button', { name: 'Lecture' }));
    await images(12);
    expect(canvas(0).time).toBe(canvas(1).time);
    expect(clockOf(0)).toBe(clockOf(1));
    // A choice made on one side is made on both.
    fireEvent.click(
      within(stage(0)).getByRole('button', { name: 'Sélectionner la voiture n° 21' }),
    );
    await images(1);
    for (const rank of [0, 1])
      expect(cell('number', within(stage(rank)).getByTestId('lab-car'))).toBe('21');
  });
});

describe('the laboratory', () => {
  it('answers to the keyboard', async () => {
    await open('direction=mur&ecran=course&t=60&voiture=3');
    const press = async (key: string, init = {}) => {
      fireEvent.keyDown(document.activeElement ?? document.body, { key, ...init });
      await images(2);
    };
    await press('c');
    expect(stage().dataset.screen).toBe('resultats');
    await press('b');
    expect(stage().dataset.screen).toBe('depassement');
    await press('a');
    expect(stage().dataset.screen).toBe('course');
    // On a French keyboard, the key of the digit gives another character.
    await press('"', { code: 'Digit3' });
    expect(stage().dataset.direction).toBe('planche');
    const first = cell('position', screen.getByTestId('lab-car'));
    await press('j');
    expect(Number(cell('position', screen.getByTestId('lab-car')))).toBe(
      (Number(first) % race.starters.length) + 1,
    );
    await press('k');
    expect(cell('position', screen.getByTestId('lab-car'))).toBe(first);
    await press('d');
    expect(document.querySelectorAll('.stage')).toHaveLength(2);
    await press('d');
    expect(document.querySelectorAll('.stage')).toHaveLength(1);
    await press('f');
    expect(screen.getByRole('button', { name: 'Quitter le plein écran' })).toBeVisible();
    await press('Escape');
    expect(screen.queryByRole('button', { name: 'Quitter le plein écran' })).toBeNull();
    // The keys of the viewer.
    await press('ArrowRight');
    expect(clockOf()).toBe(clockTime(65));
    await press('End');
    expect(clockOf()).toBe(clockTime(race.duration));
    // A combination belongs to the browser, and a list uses the letters itself.
    await press('c', { ctrlKey: true });
    screen.getByLabelText('Comparer à').focus();
    await press('c');
    expect(stage().dataset.screen).toBe('course');
  });

  it('lets the letters be switched off', async () => {
    const user = await open('direction=mur&ecran=course');
    await user.click(screen.getByLabelText('Raccourcis à une lettre ou un chiffre'));
    (document.activeElement as HTMLElement).blur();
    fireEvent.keyDown(document.body, { key: 'c' });
    fireEvent.keyDown(document.body, { key: '2', code: 'Digit2' });
    await images(1);
    expect([stage().dataset.screen, stage().dataset.direction]).toEqual(['course', 'mur']);
  });

  it('opens an event at its instant, and goes on with the race after an attempt', async () => {
    const user = await open('direction=chronometrie&ecran=resultats&t=5');
    const [first] = within(screen.getByTestId('lab-story')).getAllByRole('button');
    const told = text(first.querySelector('time'));
    await user.click(first);
    await images(2);
    expect(stage().dataset.screen).toBe('course');
    expect(clockOf()).toBe(told);
    // The replay of an attempt stops at its end. The race seen as a whole must not.
    await user.click(screen.getByRole('button', { name: /Dépassement/ }));
    await user.click(screen.getByRole('button', { name: /Relire/ }));
    await images(2);
    await user.click(screen.getByRole('button', { name: /Course complète/ }));
    const before = Number(canvas().time);
    await images(400);
    expect(Number(canvas().time)).toBeCloseTo(before + 20, 1);
  });

  it('writes the choices in the address, and the standard viewer opens at the same instant', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
    try {
      race ??= await load();
      window.history.replaceState(null, '', '/identity-lab.html?t=60&voiture=3');
      render(<Bench race={race} />);
      fireEvent.click(screen.getByRole('button', { name: /Planche technique/ }));
      fireEvent.change(within(stage()).getByRole('slider'), { target: { value: '71.5' } });
      act(() => vi.advanceTimersByTime(400));
      const query = new URLSearchParams(window.location.search);
      expect(Object.fromEntries(query)).toMatchObject({
        direction: 'planche',
        ecran: 'course',
        t: '71.5',
        voiture: '3',
      });
    } finally {
      vi.useRealTimers();
    }
  });

  it('reads the race of the site once, and says why it cannot', async () => {
    const asked: string[] = [];
    let lost = false;
    vi.stubGlobal('fetch', async (url: URL) => {
      const path = url.pathname.replace(/^.*demos\//, '');
      asked.push(path);
      if (lost) return new Response('', { status: 404 });
      return new Response(new Uint8Array(readFileSync(join(DEMOS, path))));
    });
    render(<Lab />);
    expect(screen.getByRole('status')).toHaveTextContent('Chargement');
    await screen.findByRole('heading', { name: /Mur des stands/ });
    expect(asked.every((path) => path.startsWith(`${LAB_RACE}/`))).toBe(true);
    expect(new Set(asked).size).toBe(asked.length);
    cleanup();
    lost = true;
    render(<Lab />);
    expect(await screen.findByRole('alert')).toHaveTextContent(/n’a pas pu être lue/);
    expect(screen.getByRole('link')).toHaveAttribute('href', './');
  });
});
