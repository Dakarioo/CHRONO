// Measures the laboratory of identities in a real browser, on the production build.
//
//     npm run build && npm run benchmark:lab        # under a minute, with nothing else running
//
// Writes reports/benchmarks/phase_06a/lab.json, and the same figures as a table in LAB.md. The
// viewer is measured in the same run, as a reference: the figures of two days are not comparable.
// The browser runs without a window: the drawing is done by the processor, not by a graphics card.

import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { cpus, platform, release } from 'node:os';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';
import { chromium } from '@playwright/test';
import { preview } from 'vite';

const ROOT = join(import.meta.dirname, '..');
const OUTPUT = join(ROOT, '..', 'reports', 'benchmarks', 'phase_06a');
const DIRECTIONS = [
  ['mur', 'Mur des stands'],
  ['chronometrie', 'Chronométrie'],
  ['planche', 'Planche technique'],
  ['affiche', 'Affiche de Grand Prix'],
];
const PLAYED_MS = 2000;
const TURNS = 6;

const round = (value, digits = 1) => Number(value.toFixed(digits));
const sorted = (values) => [...values].sort((a, b) => a - b);
const quantile = (values, share) => sorted(values)[Math.floor(share * (values.length - 1))];
const summary = (values) => ({
  count: values.length,
  median: round(quantile(values, 0.5)),
  max: round(Math.max(...values)),
});

const processor = () =>
  cpus().reduce(
    ([idle, total], { times }) => [
      idle + times.idle,
      total + Object.values(times).reduce((a, b) => a + b, 0),
    ],
    [0, 0],
  );
const before = processor();
await new Promise((resolve) => setTimeout(resolve, 2000));
const after = processor();
const load = round(100 * (1 - (after[0] - before[0]) / (after[1] - before[1])), 0);
if (load > 15) console.warn(`Processeur déjà occupé à ${load} % : mesures peut-être faussées.`);

const server = await preview({
  root: ROOT,
  preview: { port: 4198, strictPort: true },
  logLevel: 'error',
});
const url = 'http://localhost:4198/';
const browser = await chromium.launch({ args: ['--js-flags=--expose-gc'] });

async function visit(path) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send('Performance.enable');
  const loaded = [];
  page.on('response', async (response) => {
    const body = await response.body().catch(() => Buffer.alloc(0));
    loaded.push({ path: new URL(response.url()).pathname, body });
  });
  await page.goto(url + path);
  await page.waitForFunction(() => {
    const canvas = document.querySelector('[data-testid=lab-cars], [data-testid=cars]');
    return Number(canvas?.dataset.cars) > 0;
  });
  return { context, page, cdp, loaded };
}

const metrics = async (cdp) =>
  Object.fromEntries(
    (await cdp.send('Performance.getMetrics')).metrics.map((m) => [m.name, m.value]),
  );
async function heap(page, cdp) {
  await page.evaluate(() => window.gc());
  const { usedSize, backingStorageSize } = await cdp.send('Runtime.getHeapUsage');
  return round((usedSize + backingStorageSize) / 1e6);
}

/** Images per second while the race plays, and share of the main thread that it takes. */
async function play(page, cdp, slower = 1) {
  if (slower > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: slower });
  await page.keyboard.press('Space');
  await page.waitForTimeout(300);
  const from = await metrics(cdp);
  const intervals = await page.evaluate(
    (duration) =>
      new Promise((resolve) => {
        const found = [];
        const start = performance.now();
        let last = 0;
        requestAnimationFrame(function next(now) {
          if (last) found.push(now - last);
          last = now;
          if (now - start < duration) requestAnimationFrame(next);
          else resolve(found);
        });
      }),
    PLAYED_MS,
  );
  const to = await metrics(cdp);
  await page.keyboard.press('Space');
  if (slower > 1) await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 });
  const busy = (to.TaskDuration - from.TaskDuration) / (to.Timestamp - from.Timestamp);
  return {
    images_per_second: round((1000 * intervals.length) / intervals.reduce((a, b) => a + b, 0)),
    late_images: intervals.filter((value) => value > 25).length,
    images: intervals.length,
    main_thread_percent: round(100 * busy),
  };
}

/** Time (ms) from a key to the first image drawn after what it asks is on the page. */
const press = (page, key, code, attribute, value) =>
  page.evaluate(
    ([k, c, name, wanted]) =>
      new Promise((resolve) => {
        const start = performance.now();
        document.body.dispatchEvent(
          new KeyboardEvent('keydown', { key: k, code: c, bubbles: true, cancelable: true }),
        );
        const look = () => {
          const stage = document.querySelector('.stage');
          const canvas = stage?.querySelector('[data-testid=lab-cars]');
          const drawn = !canvas || Number(canvas.dataset.cars) > 0;
          if (stage?.dataset[name] !== wanted || !drawn) return requestAnimationFrame(look);
          // This image has just been asked for: it is on the screen at the next one.
          requestAnimationFrame(() => resolve(performance.now() - start));
        };
        look();
      }),
    [key, code, attribute, value],
  );

const results = { directions: {} };

// The viewer, as a reference, and what each of the two pages asks from the server.
const weigh = (loaded, kind) => {
  const files = loaded.filter(({ path }) => kind.test(path));
  return {
    files: files.length,
    bytes: files.reduce((sum, { body }) => sum + body.length, 0),
    gzip_bytes: files.reduce((sum, { body }) => sum + gzipSync(body).length, 0),
  };
};
const CODE = /\.(js|css)$/;
const FONTS = /\.woff2$/;
{
  const { context, page, cdp, loaded } = await visit('?course=full_race&t=101.2');
  await page.waitForTimeout(500);
  results.viewer = {
    code: weigh(loaded, CODE),
    fonts: weigh(loaded, FONTS),
    play: await play(page, cdp),
    play_slow_processor: await play(page, cdp, 4),
  };
  await context.close();
}

for (const [id] of DIRECTIONS) {
  const { context, page, cdp, loaded } = await visit(`identity-lab.html?direction=${id}&t=101.2`);
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(700);
  const found = {
    code: weigh(loaded, CODE),
    fonts: weigh(loaded, FONTS),
    heap_mb: await heap(page, cdp),
    play: await play(page, cdp),
    play_slow_processor: await play(page, cdp, 4),
  };
  await page.keyboard.press('b');
  await page.waitForTimeout(700);
  found.play_attempt = await play(page, cdp);
  results.directions[id] = found;
  await context.close();
}

// Going from one direction, or one screen, to the other, in a page already open.
{
  const { context, page, cdp } = await visit('identity-lab.html?direction=affiche&t=101.2');
  results.first_ms = {};
  results.change_ms = {};
  const times = Object.fromEntries(DIRECTIONS.map(([id]) => [id, []]));
  const first = await heap(page, cdp);
  let once = 0;
  for (let turn = 0; turn < TURNS + 1; turn++) {
    for (const [rank, [id]] of DIRECTIONS.entries()) {
      times[id].push(await press(page, String(rank + 1), `Digit${rank + 1}`, 'direction', id));
      await page.waitForTimeout(120);
    }
    // Two directions draw the speed over the whole race: its records are then read, once.
    if (turn === 0) once = await heap(page, cdp);
  }
  for (const [id] of DIRECTIONS) {
    // The page opens on the poster: going to it is a change from the second time only.
    results.first_ms[id] = id === 'affiche' ? null : round(times[id][0]);
    results.change_ms[id] = summary(times[id].slice(1));
  }
  const screens = [];
  for (let turn = 0; turn < TURNS; turn++) {
    for (const [key, screen] of [
      ['b', 'depassement'],
      ['c', 'resultats'],
      ['a', 'course'],
    ]) {
      screens.push(await press(page, key, `Key${key.toUpperCase()}`, 'screen', screen));
      await page.waitForTimeout(120);
    }
  }
  results.screen_ms = summary(screens);
  results.heap_mb = {
    opened: first,
    after_one_turn: once,
    after_changes: await heap(page, cdp),
  };
  await page.getByLabel('Comparer à').selectOption('mur');
  await page.evaluate(() => document.activeElement?.blur());
  await page.waitForTimeout(700);
  results.side_by_side = await play(page, cdp);
  await context.close();
}
await browser.close();
await server.close();

results.environment = {
  browser: `Chromium ${browser.version()}, sans fenêtre, 1440 × 900`,
  system: `${platform()} ${release()}`,
  processor: cpus()[0].model.trim(),
  other_load_percent: load,
  node: process.version,
  commit: execFileSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: ROOT }).toString().trim(),
};

const fr = (value) => String(value).replace('.', ',');
const kb = ({ gzip_bytes }) => fr(round(gzip_bytes / 1000));
const played = (m) =>
  `${fr(m.images_per_second)} images/s, ${m.late_images} en retard sur ${m.images}, ${fr(m.main_thread_percent)} %`;
const row = (name, viewer, read) =>
  `| ${name} | ${viewer} | ${DIRECTIONS.map(([id]) => read(results.directions[id], id)).join(' | ')} |`;
const lines = [
  "# Mesures du laboratoire d'identités",
  '',
  'Fichier écrit par `replay/tests/lab_benchmark.mjs`. Ne pas le modifier à la main.',
  '',
  `${results.environment.browser}. ${results.environment.processor}. Le navigateur n'a pas de fenêtre :`,
  'le processeur dessine, sans carte graphique. Les fichiers viennent de cet ordinateur : les durées',
  `ne comptent pas le réseau. Autres programmes : ${fr(load)} % du processeur. Course complète, 20 voitures,`,
  'à partir de 1:41,2. CHRONO Replay est mesuré dans la même série, comme référence.',
  '',
  `| Mesure | CHRONO Replay | ${DIRECTIONS.map(([, name]) => name).join(' | ')} |`,
  '| --- | ---: | ---: | ---: | ---: | ---: |',
  row('Course, lecture 1×, part du fil principal', played(results.viewer.play), (d) =>
    played(d.play),
  ),
  row('Course, processeur ralenti 4 fois', played(results.viewer.play_slow_processor), (d) =>
    played(d.play_slow_processor),
  ),
  row('Dépassement, lecture 1×', '–', (d) => played(d.play_attempt)),
  row('Passage à cette direction, médiane et maximum (ms)', '–', (_, id) => {
    const { median, max } = results.change_ms[id];
    return `${fr(median)} et ${fr(max)}`;
  }),
  row('Tout premier passage (ms)', '–', (_, id) => fr(results.first_ms[id] ?? '–')),
  row('Code chargé par la page, compressé (ko)', kb(results.viewer.code), (d) => kb(d.code)),
  row('Polices chargées (ko)', '0', (d) => kb(d.fonts)),
  row("Mémoire à l'ouverture (Mo)", '–', (d) => fr(d.heap_mb)),
  '',
  `Changement d'écran : ${fr(results.screen_ms.median)} ms en médiane, ${fr(results.screen_ms.max)} ms au plus, sur ${results.screen_ms.count} changements.`,
  `Deux directions côte à côte : ${played(results.side_by_side)} du fil principal.`,
  `Mémoire : ${fr(results.heap_mb.opened)} Mo à l'ouverture, ${fr(results.heap_mb.after_one_turn)} Mo une fois les quatre directions vues, ${fr(results.heap_mb.after_changes)} Mo après ${4 * (TURNS + 1) + 3 * TURNS} changements.`,
  '',
];
mkdirSync(OUTPUT, { recursive: true });
writeFileSync(join(OUTPUT, 'lab.json'), `${JSON.stringify(results, null, 2)}\n`);
writeFileSync(join(OUTPUT, 'LAB.md'), lines.join('\n'));
console.log(lines.join('\n'));
