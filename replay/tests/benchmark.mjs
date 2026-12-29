// Measures the viewer in a real browser, on the production build.
//
//     npm run build && npm run benchmark            # about a minute, with nothing else running
//
// Writes reports/benchmarks/phase_05/viewer.json, and the same figures as a table in VIEWER.md.
// The browser runs without a window: the drawing is done by the processor, not by a graphics card.

import { execFileSync } from 'node:child_process';
import { mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { cpus, platform, release, totalmem } from 'node:os';
import { join } from 'node:path';
import { gzipSync } from 'node:zlib';
import { chromium } from '@playwright/test';
import { preview } from 'vite';

const ROOT = join(import.meta.dirname, '..');
const OUTPUT = join(ROOT, '..', 'reports', 'benchmarks', 'phase_05');
const RACES = [
  { id: 'sprint', title: 'Course courte', end: 333 },
  { id: 'full_race', title: 'Course complète', end: 690 },
];
const OPENINGS = 5;
const PLAYED_MS = 4000;

const sorted = (values) => [...values].sort((a, b) => a - b);
const quantile = (values, share) => sorted(values)[Math.floor(share * (values.length - 1))];
const summary = (values) => ({
  count: values.length,
  median: round(quantile(values, 0.5)),
  p95: round(quantile(values, 0.95)),
  p99: round(quantile(values, 0.99)),
  max: round(Math.max(...values)),
});
const round = (value, digits = 2) => Number(value.toFixed(digits));

/** Share of the processor (%) that the other programs use. Above a few percent, measure later. */
async function otherLoad() {
  const read = () =>
    cpus().reduce(
      ([idle, total], { times }) => [
        idle + times.idle,
        total + Object.values(times).reduce((a, b) => a + b, 0),
      ],
      [0, 0],
    );
  const before = read();
  await new Promise((resolve) => setTimeout(resolve, 2000));
  const after = read();
  return round(100 * (1 - (after[0] - before[0]) / (after[1] - before[1])), 0);
}
const load = await otherLoad();
if (load > 15)
  console.warn(`Processeur déjà occupé à ${load} % : ces mesures peuvent être faussées.`);

const server = await preview({
  root: ROOT,
  preview: { port: 4197, strictPort: true },
  logLevel: 'error',
});
const url = 'http://localhost:4197/';
const browser = await chromium.launch({ args: ['--js-flags=--expose-gc'] });
const version = browser.version();

/** Page of a visitor who has nothing in his cache. */
async function visit(path = '') {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  await cdp.send('Performance.enable');
  await page.goto(url + path);
  return { context, page, cdp };
}

const metrics = async (cdp) =>
  Object.fromEntries(
    (await cdp.send('Performance.getMetrics')).metrics.map((m) => [m.name, m.value]),
  );

/** Memory (MB) of the objects and of the tables of numbers, once the garbage is collected. */
async function heap(page, cdp) {
  await page.evaluate(() => window.gc());
  const { usedSize, backingStorageSize } = await cdp.send('Runtime.getHeapUsage');
  return round((usedSize + backingStorageSize) / 1e6, 1);
}

const shown = (page, time = 0) =>
  page.waitForFunction(
    (wanted) => {
      const canvas = document.querySelector('[data-testid=cars]');
      return Number(canvas?.dataset.cars) > 0 && Number(canvas.dataset.time) >= wanted;
    },
    time,
    { polling: 'raf' },
  );

/** Time (ms) from the click on a race to its first image with cars. */
const openFrom = (page, title) =>
  page.evaluate(
    (name) =>
      new Promise((resolve) => {
        const start = performance.now();
        [...document.querySelectorAll('.demos button')]
          .find((button) => button.textContent.includes(name))
          .click();
        const look = () => {
          if (Number(document.querySelector('[data-testid=cars]')?.dataset.cars) > 0) {
            resolve(performance.now() - start);
          } else requestAnimationFrame(look);
        };
        look();
      }),
    title,
  );

/** Interval between the images while the race plays, and share of the main thread that it takes. */
async function play(page, cdp, rate) {
  await page.getByRole('button', { name: `${rate}×`, exact: true }).click();
  await page.keyboard.press('Space');
  await page.waitForTimeout(400);
  const before = await metrics(cdp);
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
  const after = await metrics(cdp);
  await page.keyboard.press('Space');
  const busy = (after.TaskDuration - before.TaskDuration) / (after.Timestamp - before.Timestamp);
  return {
    interval_ms: summary(intervals),
    images_per_second: round((1000 * intervals.length) / intervals.reduce((a, b) => a + b, 0), 1),
    late_images: intervals.filter((value) => value > 25).length,
    main_thread_percent: round(100 * busy, 1),
  };
}

/** Time (ms) from a move of the slider to the image that shows this time, for each time given. */
const seeks = (page, times) =>
  page.evaluate(async (wanted) => {
    const slider = document.querySelector('.timeline input');
    const canvas = document.querySelector('[data-testid=cars]');
    const { set } = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
    const found = [];
    for (const time of wanted) {
      const start = performance.now();
      set.call(slider, String(time));
      slider.dispatchEvent(new Event('input', { bubbles: true }));
      await new Promise((resolve) => {
        const look = () => {
          const { time: at, cars } = canvas.dataset;
          if (Math.abs(Number(at) - time) < 1e-6 && Number(cars) > 0) resolve();
          else requestAnimationFrame(look);
        };
        look();
      });
      found.push(performance.now() - start);
    }
    return found;
  }, times);

/** Longest and usual image while something is done once per image. */
const during = (page, kind, count) =>
  page.evaluate(
    ([what, images]) =>
      new Promise((resolve) => {
        const slider = document.querySelector('.timeline input');
        const { set } = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
        const rows = [...document.querySelectorAll('.leaderboard tbody tr button')];
        const found = [];
        let [k, last] = [0, 0];
        requestAnimationFrame(function next(now) {
          if (last) found.push(now - last);
          last = now;
          if (k === images) return resolve(found);
          if (what === 'scrub') {
            // Back and forth over the whole race.
            const share = 0.5 + 0.49 * Math.sin(k / 7);
            set.call(slider, String(share * Number(slider.max)));
            slider.dispatchEvent(new Event('input', { bubbles: true }));
          } else if (what === 'back') {
            document.querySelector('[aria-label="Reculer de 5 s"]').click();
          } else rows[k % rows.length].click();
          k++;
          requestAnimationFrame(next);
        });
      }),
    [kind, count],
  );

const results = { races: {} };
for (const { id, title, end } of RACES) {
  const race = {};
  const openings = [];
  const parsing = [];
  for (let k = 0; k < OPENINGS; k++) {
    const { context, page } = await visit();
    await page.getByRole('button', { name: `Ouvrir ${title}` }).waitFor();
    openings.push(await openFrom(page, title));
    parsing.push(
      await page.evaluate(
        () => performance.getEntriesByName('chrono:parse', 'measure').at(-1).duration,
      ),
    );
    await context.close();
  }
  race.open_ms = summary(openings);
  race.parse_ms = summary(parsing);

  const { context, page, cdp } = await visit(`?course=${id}&mesures`);
  await shown(page);
  race.heap_open_mb = await heap(page, cdp);
  race.play_1x = await play(page, cdp, '1');
  race.play_8x = await play(page, cdp, '8');
  const [, median, p95] = /dessin ([\d.]+) ms, 95 % sous ([\d.]+)/.exec(
    await page.getByTestId('performance').innerText(),
  );
  race.draw_ms = { median: Number(median), p95: Number(p95) };
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  race.play_8x_slow_processor = await play(page, cdp, '8');
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 1 });
  race.scrub_ms = summary(await during(page, 'scrub', 180));
  await page.keyboard.press('End');
  race.back_ms = summary(await during(page, 'back', 120));
  race.select_ms = summary(await during(page, 'select', 60));
  const inside = Array.from({ length: 40 }, (_, k) => 30 + ((k * 7.3) % 25));
  race.seek_near_ms = summary(await seeks(page, inside));
  await page.waitForTimeout(500);
  race.heap_whole_race_mb = await heap(page, cdp);
  await context.close();

  // Without the panel of the car, which reads the whole race: slices that were never read.
  const far = await visit(`?course=${id}`);
  await shown(far.page);
  await far.page.getByRole('tab', { name: 'Moments' }).click();
  const times = Array.from({ length: Math.floor(end / 60) }, (_, k) => end - 15 - 60 * k);
  race.seek_far_ms = summary(await seeks(far.page, times));
  await far.context.close();
  results.races[id] = race;
}

// Going from one race to the other: what a visitor waits, and what stays in memory.
{
  const { context, page, cdp } = await visit('?course=sprint');
  await shown(page);
  const changes = [];
  const heaps = [];
  for (let k = 0; k < 8; k++) {
    const { title } = RACES[(k + 1) % 2];
    await page.getByRole('button', { name: 'Changer de course' }).click();
    await page.getByRole('button', { name: `Ouvrir ${title}` }).waitFor();
    changes.push(await openFrom(page, title));
    await page.waitForTimeout(700);
    if (k % 2) heaps.push(await heap(page, cdp));
  }
  results.change_ms = summary(changes);
  results.heap_after_changes_mb = heaps;
  await context.close();
}
await browser.close();
await server.close();

const files = (directory) =>
  readdirSync(directory, { recursive: true, withFileTypes: true })
    .filter((entry) => entry.isFile())
    .map((entry) => join(entry.parentPath, entry.name));
const code = files(join(ROOT, 'dist')).filter((path) => !path.includes('demos'));
results.sizes = {
  code_bytes: code.reduce((sum, path) => sum + statSync(path).size, 0),
  code_gzip_bytes: code.reduce((sum, path) => sum + gzipSync(readFileSync(path)).length, 0),
  ...Object.fromEntries(
    RACES.map(({ id }) => [
      `${id}_bytes`,
      files(join(ROOT, 'dist', 'demos', id)).reduce((sum, path) => sum + statSync(path).size, 0),
    ]),
  ),
};
results.environment = {
  browser: `Chromium ${version}, sans fenêtre, 1440 × 900`,
  system: `${platform()} ${release()}`,
  processor: cpus()[0].model.trim(),
  logical_cores: cpus().length,
  other_load_percent: load,
  memory_gb: round(totalmem() / 2 ** 30, 0),
  node: process.version,
  commit: execFileSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: ROOT }).toString().trim(),
};

const fr = (value) => String(value).replace('.', ',');
const both = (read) => RACES.map(({ id }) => read(results.races[id])).join(' | ');
// A share of a handful of measures means nothing.
const spread = (m) =>
  `${fr(m.median)} (${m.count >= 40 ? `95 % sous ${fr(m.p95)}, ` : ''}maximum ${fr(m.max)})`;
const played = (m) =>
  `${fr(m.images_per_second)} images/s, ${m.late_images} en retard, ${fr(m.main_thread_percent)} %`;
const lines = [
  '# Mesures du lecteur',
  '',
  'Fichier écrit par `replay/tests/benchmark.mjs`. Ne pas le modifier à la main.',
  '',
  `${results.environment.browser}. ${results.environment.processor}. Le navigateur n'a pas de`,
  'fenêtre : le processeur dessine, sans carte graphique. Les fichiers viennent de cet ordinateur :',
  `les durées de chargement ne comptent pas le réseau. Autres programmes : ${fr(load)} % du processeur.`,
  '',
  '| Mesure | Course courte, 8 voitures | Course complète, 20 voitures |',
  '| --- | ---: | ---: |',
  `| Ouverture, du clic à la première image (ms) | ${both((r) => spread(r.open_ms))} |`,
  `| dont lecture et contrôle des JSON (ms) | ${both((r) => spread(r.parse_ms))} |`,
  `| Dessin d'une image (ms) | ${both((r) => `${fr(r.draw_ms.median)} (95 % sous ${fr(r.draw_ms.p95)})`)} |`,
  `| Lecture 1×, part du fil principal | ${both((r) => played(r.play_1x))} |`,
  `| Lecture 8× | ${both((r) => played(r.play_8x))} |`,
  `| Lecture 8×, processeur ralenti 4 fois | ${both((r) => played(r.play_8x_slow_processor))} |`,
  `| Déplacement, positions en mémoire (ms) | ${both((r) => spread(r.seek_near_ms))} |`,
  `| Déplacement, positions jamais lues (ms) | ${both((r) => spread(r.seek_far_ms))} |`,
  `| Balayage rapide, durée d'une image (ms) | ${both((r) => spread(r.scrub_ms))} |`,
  `| Retours de 5 s à chaque image (ms) | ${both((r) => spread(r.back_ms))} |`,
  `| Sélections successives (ms) | ${both((r) => spread(r.select_ms))} |`,
  `| Mémoire à l'ouverture (Mo) | ${both((r) => fr(r.heap_open_mb))} |`,
  `| Mémoire, course entière lue (Mo) | ${both((r) => fr(r.heap_whole_race_mb))} |`,
  `| Taille du paquet (Mo) | ${RACES.map(({ id }) => fr(round(results.sizes[`${id}_bytes`] / 1e6))).join(' | ')} |`,
  '',
  '« En retard » : images affichées plus de 25 ms après la précédente.',
  '',
  `- Changement de course (ms) : ${spread(results.change_ms)}.`,
  `- Mémoire après 2, 4, 6 et 8 changements (Mo) : ${results.heap_after_changes_mb.map(fr).join(', ')}.`,
  `- Code du site : ${Math.round(results.sizes.code_bytes / 1e3)} ko, ${Math.round(results.sizes.code_gzip_bytes / 1e3)} ko compressés.`,
  '',
];
mkdirSync(OUTPUT, { recursive: true });
writeFileSync(join(OUTPUT, 'viewer.json'), `${JSON.stringify(results, null, 2)}\n`);
writeFileSync(join(OUTPUT, 'VIEWER.md'), lines.join('\n'));
console.log(lines.join('\n'));
