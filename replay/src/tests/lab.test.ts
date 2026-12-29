/**
 * What the directions of the laboratory share: the choices, the facts, the tokens, the signs.
 * The facts are compared with the files that the engine wrote, not with the package.
 */

import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { beforeAll, describe, expect, it, vi } from 'vitest';
import type { Attempt } from '../data/format';
import type { Race } from '../data/race';
import { fixed, gapText, lapTime, STATUS } from '../data/text';
import { sequenceOf } from '../events/Overtakes';
import { DIRECTIONS } from '../identity-lab/directions';
import {
  attemptFor,
  attemptNear,
  entrant,
  factsAt,
  lapsOf,
  MOST_EVENTS,
  measureAt,
  notable,
  outcomeOf,
  passageOf,
  phaseAt,
  rowsAt,
} from '../identity-lab/facts';
import { ICONS, type IconSet, iconOf } from '../identity-lab/kit/icons';
import {
  fitIn,
  type Painter,
  type Placed,
  Plotter,
  type Tag,
  Tags,
} from '../identity-lab/kit/plotter';
import { TOKENS, type Tokens } from '../identity-lab/kit/tokens';
import { duelOf, headingOf, marksOf } from '../identity-lab/kit/trajectories';
import { icons as plateIcons } from '../identity-lab/plate/icons';
import { painter as platePainter } from '../identity-lab/plate/painter';
import { icons as posterIcons } from '../identity-lab/poster/icons';
import { painter as posterPainter } from '../identity-lab/poster/painter';
import {
  addressOf,
  DIRECTION_IDS,
  type LabUi,
  openingAttempt,
  readAddress,
  reduceLab,
  SCREENS,
} from '../identity-lab/state';
import { icons as timingIcons } from '../identity-lab/timing/icons';
import { painter as timingPainter } from '../identity-lab/timing/painter';
import { icons as wallIcons } from '../identity-lab/wall/icons';
import { painter as wallPainter } from '../identity-lab/wall/painter';
import type { Size } from '../rendering/camera';
import { DEMOS, EXPORT, json, load, table } from './fixture';

let race: Race;
let full: Race;
beforeAll(async () => {
  [race, full] = await Promise.all([load(), load(join(DEMOS, 'full_race'))]);
  for (const { positions } of [race, full])
    for (let index = 0; index < positions.count; index++) await positions.load(index);
}, 60_000);

const start = (search = ''): LabUi => readAddress(full, search).ui;

describe('the choices', () => {
  it('open on the first real overtake after a whole lap, by a rule', () => {
    const { ui, time } = readAddress(full, '');
    const attempt = openingAttempt(full);
    const lap = Math.max(...full.laps.map((car) => car.laps[0]?.end_s ?? 0));
    const earlier = full.attempts.filter(
      (item) => item.started_s > lap && item.started_s < (attempt?.started_s ?? 0),
    );
    expect(attempt?.outcome).toBe('success');
    expect(attempt?.lapping).toBe(false);
    expect(earlier.every((item) => item.lapping || item.outcome !== 'success')).toBe(true);
    expect(time).toBe(attempt?.level_s);
    expect(full.starters[ui.car].id).toBe(attempt?.attacker);
  });

  it('are found again in the address', () => {
    const search =
      '?direction=affiche&ecran=resultats&face=planche&t=250.5&voiture=4&tentative=60&largeur=820&plein=';
    const { ui, time } = readAddress(full, search);
    expect(ui).toMatchObject({
      direction: 'affiche',
      screen: 'resultats',
      beside: 'planche',
      width: 820,
      bare: true,
    });
    expect(full.starters[ui.car].number).toBe(4);
    expect(ui.attempt?.id).toBe(60);
    expect(time).toBe(250.5);
    expect(addressOf(full, ui, time)).toBe(search);
  });

  it('survive an address that means nothing', () => {
    const { ui, time } = readAddress(
      full,
      '?direction=neon&ecran=x&face=mur&t=abc&voiture=99&tentative=9999&largeur=3',
    );
    expect(ui).toMatchObject({ direction: 'mur', screen: 'course', beside: null, width: 0 });
    expect(ui.attempt).toBe(openingAttempt(full));
    expect(time).toBe(0);
    expect(readAddress(full, '?t=99999').time).toBe(full.duration);
    expect(readAddress(full, '?t=-3').time).toBe(0);
  });

  it('keep the car, the attempt and the event when the direction or the screen changes', () => {
    const attempt = full.attempts[40];
    let ui = reduceLab(start(), { type: 'event', id: 77, car: 6, attempt });
    const kept = { car: ui.car, attempt: ui.attempt, event: ui.event };
    for (const id of DIRECTION_IDS) {
      ui = reduceLab(ui, { type: 'direction', id });
      for (const screen of SCREENS) {
        ui = reduceLab(ui, { type: 'screen', id: screen.id });
        expect(ui).toMatchObject({ ...kept, direction: id, screen: screen.id });
      }
    }
  });

  it('never show the same direction twice', () => {
    let ui = reduceLab(start('?direction=mur'), { type: 'beside', id: 'planche' });
    expect([ui.direction, ui.beside]).toEqual(['mur', 'planche']);
    ui = reduceLab(ui, { type: 'direction', id: 'planche' });
    expect([ui.direction, ui.beside]).toEqual(['planche', 'mur']);
    ui = reduceLab(ui, { type: 'beside', id: 'planche' });
    expect([ui.direction, ui.beside]).toEqual(['mur', 'planche']);
    ui = reduceLab({ ...ui, beside: null }, { type: 'beside', id: 'mur' });
    expect(ui.direction).not.toBe(ui.beside);
  });

  it('show the chosen attempt around its instant, else the one of the moment', () => {
    const chosen = full.attempts[30];
    const { from, to } = sequenceOf(chosen, full.duration);
    expect(attemptFor(full, chosen, from)).toBe(chosen);
    expect(attemptFor(full, chosen, to)).toBe(chosen);
    const later = to + 60;
    const shown = attemptFor(full, chosen, later);
    expect(shown).toBe(attemptNear(full, later));
    expect(shown?.started_s).toBeLessThanOrEqual(later);
    expect(attemptFor(full, null, 0)).toBe(full.attempts[0]);
  });
});

describe('the facts', () => {
  it('give the recorded classification, at every record', () => {
    const rows = table(EXPORT, 'classification_history');
    const cars = race.starters.length;
    for (let index = 0; index < race.history.times.length; index++) {
      const lines = rows.slice(index * cars, (index + 1) * cars);
      const gap = (line: (typeof lines)[number]) =>
        line.gap_leader_s === '' ? Number.NaN : Number(line.gap_leader_s);
      expect(
        rowsAt(race, index).map(({ id, position, laps, status }) => [id, position, laps, status]),
      ).toEqual(
        lines.map((line) => [
          line.car,
          Number(line.position),
          Number(line.laps),
          STATUS[line.status],
        ]),
      );
      rowsAt(race, index).forEach((row, rank) => {
        // The export has one more digit than the package: they agree within its last one.
        const [shown, wanted] = [
          row.gap,
          gapText(rank + 1, Number(lines[rank].laps_down), gap(lines[rank])),
        ].map((text) => Number(text.replace(',', '.').replace('+', '')));
        if (Number.isNaN(wanted)) expect(shown).toBeNaN();
        else expect(Math.abs(shown - wanted)).toBeLessThanOrEqual(0.0011);
      });
    }
  });

  it('give the last recorded speed, state and place of a car', () => {
    const recorded = table(EXPORT, 'positions');
    let compared = 0;
    for (let k = 0; k < recorded.length; k += 37) {
      const line = recorded[k];
      const car = race.ranks.get(line.car) ?? -1;
      const shown = measureAt(race, car, Number(line.time_s));
      if (!shown) throw new Error(`${line.car} absente à ${line.time_s}`);
      expect(shown.speed).toBeCloseTo(3.6 * Number(line.speed_mps), 5);
      expect(shown.acceleration).toBeCloseTo(Number(line.acceleration_mps2), 5);
      expect([shown.lap, shown.position, shown.code]).toEqual([
        Number(line.lap),
        Number(line.position),
        line.state,
      ]);
      compared++;
    }
    expect(compared).toBeGreaterThan(150);
    // A car that has not started, or that is gone, has no measure: none is made up.
    const absent = race.starters.findIndex((starter) => starter.last_s === null);
    if (absent >= 0) expect(measureAt(race, absent, 10)).toBeNull();
  });

  it('tell nothing that is still to come', () => {
    const events = notable(full);
    for (const time of [0, 101.2, 300, full.duration]) {
      const facts = factsAt(full, events, time);
      expect(facts.length).toBeLessThanOrEqual(MOST_EVENTS);
      expect(facts.every((fact) => fact.time <= time + 1e-6)).toBe(true);
      expect(facts.map((fact) => fact.time)).toEqual(
        facts.map((fact) => fact.time).sort((a, b) => b - a),
      );
      for (const fact of facts) {
        const told = full.events.find((event) => event.id === fact.id);
        expect(told?.time_s).toBe(fact.time);
      }
    }
    const laps = lapsOf(full, 0, 130);
    expect(laps.every((lap) => lap.end_s <= 130)).toBe(true);
    expect(laps.length).toBeLessThan(full.laps[0].laps.length);
  });

  it('read an attempt without changing it', () => {
    for (const attempt of full.attempts) {
      const passage = passageOf(full, attempt);
      expect(passage).toMatchObject({
        id: attempt.id,
        started: attempt.started_s,
        ended: attempt.ended_s,
        level: attempt.level_s,
        success: attempt.outcome === 'success',
        startGap: attempt.start_gap_m,
      });
      expect(passage.attacker.id).toBe(attempt.attacker);
      expect(passage.target.id).toBe(attempt.target);
      expect(phaseAt(passage, attempt.started_s - 0.1)).toBe('before');
      if (attempt.ended_s !== null) expect(phaseAt(passage, attempt.ended_s)).toBe('after');
      if (attempt.level_s !== null && attempt.level_s < (attempt.ended_s ?? Infinity))
        expect(phaseAt(passage, attempt.level_s)).toBe('level');
      expect(passage.outcome).not.toBe('');
      expect(passage.corner).toMatch(/virage/);
    }
  });

  it('give the final classification and the figures of the engine', () => {
    const { lines, winner, figures, story } = outcomeOf(race);
    const rows = table(EXPORT, 'classification');
    const result = json(EXPORT, 'race_result');
    expect(
      lines.map((line) => [line.id, line.position, line.laps, line.time, line.best, line.status]),
    ).toEqual(
      rows.map((row) => [
        row.car,
        row.position || '–',
        Number(row.laps),
        lapTime(row.total_time_s ? Number(row.total_time_s) : null),
        lapTime(row.best_lap_s ? Number(row.best_lap_s) : null),
        STATUS[row.status],
      ]),
    );
    expect(winner?.id).toBe(rows[0].car);
    expect(lines[1].gap).toBe(`+${fixed(Number(rows[1].gap_s), 3)}`);
    const value = (key: string) => figures.find((figure) => figure.key === key)?.value;
    const { statistics } = result;
    expect(value('overtakes')).toBe(String(statistics.attempts.success ?? 0));
    expect(value('finished')).toBe(String(statistics.finished));
    expect(value('retired')).toBe(String(statistics.retired));
    expect(value('off')).toBe(String(statistics.off_track));
    expect(value('contacts')).toBe(String(statistics.contacts));
    const best = Math.min(...rows.filter((row) => row.best_lap_s).map((row) => +row.best_lap_s));
    expect(value('best')).toBe(lapTime(best));
    const ids = new Set(
      json(EXPORT, 'race_events').events.map((event: { id: number }) => event.id),
    );
    expect(story.every((fact) => ids.has(fact.id))).toBe(true);
  });
});

describe('the two cars of an attempt', () => {
  it('are placed by the records alone', async () => {
    const attempts = [full.attempts[0], openingAttempt(full), full.attempts[100]];
    for (const attempt of attempts) {
      if (!attempt) throw new Error('tentative absente');
      const duel = await duelOf(full, attempt);
      const { from, to } = sequenceOf(attempt, full.duration);
      for (const path of [duel.attacker, duel.target]) {
        expect(path.time.length).toBeGreaterThan(10);
        expect(path.time[0]).toBeGreaterThanOrEqual(from - 1e-6);
        expect(path.time.at(-1)).toBeLessThanOrEqual(to + 1e-6);
        // Never back, and never faster than the recorded speeds: no lap is counted twice.
        for (let k = 1; k < path.time.length; k++) {
          const step = path.place[k] - path.place[k - 1];
          const fastest = Math.max(path.speed[k], path.speed[k - 1]) / 3.6;
          expect(step).toBeGreaterThanOrEqual(-1e-3);
          expect(step).toBeLessThanOrEqual((path.time[k] - path.time[k - 1]) * fastest + 0.35);
        }
      }
      // The gap at the decision is the one that the engine wrote with the attempt.
      const rank = duel.gap.time.findIndex((time) => time >= attempt.started_s - 1e-6);
      expect(Math.abs(duel.gap.metres[rank] - attempt.start_gap_m)).toBeLessThan(2.5);
      const { start: begun, level, end } = marksOf(duel, attempt);
      if (begun !== null && end !== null) expect(end).toBeGreaterThan(begun);
      if (level !== null && begun !== null) expect(level).toBeGreaterThan(begun);
    }
  });

  it('are seen along the road, whatever the attempt', () => {
    for (const attempt of full.attempts) {
      const heading = headingOf(full, attempt);
      expect(Number.isFinite(heading)).toBe(true);
    }
  });
});

describe('the map', () => {
  it('keeps the whole track in the free area', () => {
    const bounds = { minX: -100, maxX: 300, minY: 0, maxY: 100 };
    const size = { width: 900, height: 500 };
    const insets = { top: 50, right: 100, bottom: 20, left: 10 };
    const { x, y, scale } = fitIn(bounds, size, insets);
    const left = size.width / 2 + (bounds.minX - x) * scale;
    const right = size.width / 2 + (bounds.maxX - x) * scale;
    const top = size.height / 2 - (bounds.maxY - y) * scale;
    const bottom = size.height / 2 - (bounds.minY - y) * scale;
    expect(left).toBeGreaterThanOrEqual(insets.left - 1e-6);
    expect(right).toBeLessThanOrEqual(size.width - insets.right + 1e-6);
    expect(top).toBeGreaterThanOrEqual(insets.top - 1e-6);
    expect(bottom).toBeLessThanOrEqual(size.height - insets.bottom + 1e-6);
  });

  it('moves the numbers and never the cars', () => {
    const cars = Array.from({ length: 5 }, (_, car) => ({
      who: entrant(full, car),
      pose: { x: 0, y: 0, heading: 0, row: 0, interpolated: false },
      at: { x: 100 + 6 * car, y: 100 },
      code: '',
    })) as unknown as Placed[];
    const scene = { cars, size: { width: 400, height: 300 }, covers: [] };
    const before = JSON.stringify(cars.map((car) => car.at));
    const tags = new Tags(18, 20, 14).place(scene, (car) => car.who.car);
    expect(JSON.stringify(cars.map((car) => car.at))).toBe(before);
    expect(new Set(tags.map((tag) => tag.car.who.car)).size).toBe(5);
    for (const [k, a] of tags.entries())
      for (const b of tags.slice(k + 1))
        expect(Math.abs(a.x - b.x) >= 20 || Math.abs(a.y - b.y) >= 14).toBe(true);
    // The same scene again: the numbers stay where they are.
    const again = new Tags(18, 20, 14);
    const first = again.place(scene, (car) => car.who.car);
    expect(again.place(scene, (car) => car.who.car)).toEqual(first);
  });

  // Sizes of the map of each direction, from a large window to a phone.
  it.each([
    [
      'wall',
      wallPainter,
      [
        [850, 589],
        [690, 479],
        [360, 320],
      ],
    ],
    [
      'timing',
      timingPainter,
      [
        [504, 318],
        [776, 340],
        [332, 270],
      ],
    ],
    [
      'plate',
      platePainter,
      [
        [1022, 567],
        [862, 455],
        [350, 299],
      ],
    ],
    [
      'poster',
      posterPainter,
      [
        [668, 503],
        [604, 422],
        [360, 330],
      ],
    ],
  ] satisfies [string, Painter, number[][]][])(
    'keeps every number in sight through the race: %s',
    (_, painter, sizes) => {
      const tokens = Object.fromEntries(TOKENS.map((name) => [name, '1'])) as Tokens;
      const placed = vi.spyOn(Tags.prototype, 'place');
      const attempt = openingAttempt(full) as Attempt;
      const pair = [attempt.attacker, attempt.target].map((id) => full.ranks.get(id) ?? 0) as [
        number,
        number,
      ];
      let [numbers, covered] = [0, 0];
      for (const [width, height] of sizes) {
        const canvas = () => document.createElement('canvas');
        const map = new Plotter(full, painter, tokens, canvas(), canvas());
        map.resize(width, height, 1);
        const look = (from: number, to: number, step: number) => {
          for (let time = from; time < to; time += step) {
            map.draw(time);
            const { value } = placed.mock.results.at(-1) as { value: Tag[] };
            const { width: w, height: h } = placed.mock.contexts.at(-1) as unknown as Size;
            for (const { car, x, y } of value) {
              const { at } = car;
              if (at.x < 0 || at.y < 0 || at.x > width || at.y > height) continue;
              numbers += 1;
              expect(x).toBeGreaterThanOrEqual(w / 2);
              expect(y).toBeGreaterThanOrEqual(h / 2);
              expect(x).toBeLessThanOrEqual(width - w / 2);
              expect(y).toBeLessThanOrEqual(height - h / 2);
              covered += Number(
                value.some(
                  (other) =>
                    other.car !== car &&
                    Math.abs(other.x - x) < w - 1 &&
                    Math.abs(other.y - y) < h - 1,
                ),
              );
            }
            placed.mockClear();
          }
        };
        map.setView({ selected: 16, pair: null, follow: null, turn: 0 });
        look(0, full.duration, 2);
        map.setView({ selected: 16, pair: null, follow: [16], turn: 0 });
        look(0, 120, 2);
        map.setView({ selected: null, pair, follow: pair, turn: headingOf(full, attempt) });
        look(attempt.started_s - 4, attempt.started_s + 7, 0.5);
        map.destroy();
      }
      placed.mockRestore();
      expect(numbers).toBeGreaterThan(15_000);
      // On the crowded grid of a phone, two numbers may still touch. Never more than one in a thousand.
      expect(covered / numbers).toBeLessThan(0.001);
    },
  );
});

// Tokens and signs --------------------------------------------------------------------------------

const LAB = join(import.meta.dirname, '..', 'identity-lab');

/** The tokens of a direction as its style sheet writes them, the references followed. */
function tokensOf(folder: string): Record<string, string> {
  const text = readFileSync(join(LAB, folder, 'tokens.css'), 'utf-8').replace(/\/\*.*?\*\//gs, '');
  const body = text.slice(text.indexOf(`.${folder} {`));
  const own = Object.fromEntries(
    [...body.slice(0, body.indexOf('\n}')).matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(
      ([, name, value]) => [name, value.replace(/\s+/g, ' ').trim()],
    ),
  );
  const follow = (value: string): string =>
    value.replace(/var\((--[\w-]+)\)/g, (_, name) => follow(own[name] ?? '?'));
  return Object.fromEntries(Object.entries(own).map(([name, value]) => [name, follow(value)]));
}

function contrast(first: string, second: string): number {
  const [a, b] = [first, second].map((hex) => {
    if (!/^#[0-9a-f]{6}$/.test(hex)) throw new Error(`${hex} : couleur attendue`);
    const [r, g, blue] = [1, 3, 5]
      .map((at) => Number.parseInt(hex.slice(at, at + 2), 16) / 255)
      .map((value) => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * blue;
  });
  return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
}

const SETS: Record<string, IconSet> = {
  wall: wallIcons,
  timing: timingIcons,
  plate: plateIcons,
  poster: posterIcons,
};

describe.each(DIRECTIONS.map((item) => [item.className] as const))('the tokens of %s', (folder) => {
  const tokens = tokensOf(folder);

  it('are all there, and nothing else', () => {
    expect(Object.keys(tokens).sort()).toEqual([...TOKENS].sort());
    expect(Object.values(tokens).filter((value) => value.includes('?'))).toEqual([]);
  });

  it('keep the texts legible: 4.5 to 1', () => {
    const pairs = [
      ['--text', '--surface'],
      ['--text-muted', '--surface'],
      ['--on-accent', '--accent'],
      ['--on-select', '--select'],
      ['--on-attack', '--attack'],
      ['--success', '--surface'],
      ['--failure', '--surface'],
      ['--error', '--surface'],
    ] as const;
    for (const [text, ground] of pairs) {
      const found = contrast(tokens[text], tokens[ground]);
      expect(found, `${text} sur ${ground}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it('keep the signs visible: 3 to 1', () => {
    for (const name of ['--focus', '--line-strong', '--road-edge', '--chart-line']) {
      expect(contrast(tokens[name], tokens['--surface']), name).toBeGreaterThanOrEqual(3);
    }
  });

  it('never leave a colour outside the tokens', () => {
    const sheet = readFileSync(join(LAB, folder, `${folder}.css`), 'utf-8');
    // A direction may name a step of its own, at the top of its sheet, and nowhere else.
    const loose = sheet
      .split('\n')
      .filter((line) => /#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(/i.test(line))
      .filter((line) => !/^\s{2}--[\w-]+:/.test(line));
    expect(loose).toEqual([]);
  });

  it('come with a complete set of signs, all different', () => {
    const set = SETS[folder];
    expect(Object.keys(set).sort()).toEqual([...ICONS].sort());
    const shapes = Object.entries(set).filter(([name]) => name !== 'slow');
    expect(new Set(shapes.map(([, path]) => path)).size).toBe(shapes.length);
  });
});

describe('the directions', () => {
  it('are four, each with its number, its typefaces, its icons and its curves', () => {
    expect(DIRECTIONS.map((item) => item.id)).toEqual([...DIRECTION_IDS]);
    expect(DIRECTIONS.map((item) => item.number)).toEqual([1, 2, 3, 4]);
    const all = DIRECTIONS.map((item) => tokensOf(item.className));
    for (const name of ['--font-text', '--surface', '--accent', '--motion-ease', '--size-hero']) {
      expect(new Set(all.map((tokens) => tokens[name])).size, name).toBe(4);
    }
    for (const name of ICONS) {
      expect(new Set(Object.values(SETS).map((set) => set[name])).size, name).toBe(4);
    }
  });

  it('have a sign for every kind of event', () => {
    for (const event of [...race.events, ...full.events]) {
      expect(ICONS).toContain(iconOf(event.type));
    }
  });
});
