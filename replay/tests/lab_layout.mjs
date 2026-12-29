// Measures what can be counted on the twelve compositions: sizes, places, contrasts, likeness.
//
//     npm run build && npm run measure:lab          # about fifteen seconds
//
// Writes reports/benchmarks/phase_06a/layout.json, and the same figures as a table in LAYOUT.md.
// These figures say nothing of beauty nor of understanding: people do, see docs/IDENTITY_LAB.md.

import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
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
const SCREENS = ['course', 'depassement', 'resultats'];
const WINDOWS = { large: [1440, 900], laptop: [1280, 720], phone: [390, 844] };
const PAIRS = [
  ['--text', '--surface'],
  ['--text-muted', '--surface'],
  ['--on-accent', '--accent'],
  ['--on-select', '--select'],
  ['--on-attack', '--attack'],
  ['--success', '--surface'],
  ['--failure', '--surface'],
];
const round = (value, digits = 1) => Number(value.toFixed(digits));

const server = await preview({
  root: ROOT,
  preview: { port: 4199, strictPort: true },
  logLevel: 'error',
});
const browser = await chromium.launch();
const images = {};

/** One composition alone, as a product would show it: without the bar of the laboratory. */
async function look(direction, screen, window) {
  const [width, height] = WINDOWS[window];
  const page = await browser.newPage({ viewport: { width, height } });
  await page.goto(
    `http://localhost:4199/identity-lab.html?direction=${direction}&ecran=${screen}&t=101.2&plein`,
  );
  await page.waitForSelector('.stage [data-cell=clock]');
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(900);
  const found = await page.evaluate((pairs) => {
    const stage = document.querySelector('.stage');
    const pane = stage.parentElement;
    const foot = stage.querySelector('footer').getBoundingClientRect().top;
    const shown = (element) => {
      const box = element.getBoundingClientRect();
      return box.top >= -1 && box.bottom <= foot + 1 && box.height > 0;
    };
    const sizes = [];
    const walker = document.createTreeWalker(stage, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const parent = walker.currentNode.parentElement;
      if (!walker.currentNode.textContent.trim() || parent.closest('.hidden, option')) continue;
      if (parent.getClientRects().length) {
        sizes.push(Number.parseFloat(getComputedStyle(parent).fontSize));
      }
    }
    const rows = [...stage.querySelectorAll('tr[data-car]')];
    const map = stage.querySelector('[data-testid=lab-cars]')?.getBoundingClientRect();
    const style = getComputedStyle(stage);
    const light = (colour) => {
      // The build shortens what it can: #ffffff becomes #fff.
      const hex = colour.length === 4 ? colour.replace(/[0-9a-f]/gi, '$&$&') : colour;
      const [r, g, b] = [1, 3, 5]
        .map((at) => Number.parseInt(hex.slice(at, at + 2), 16) / 255)
        .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const contrasts = pairs.map((names) => {
      const [a, b] = names.map((name) => light(style.getPropertyValue(name).trim()));
      return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    });
    return {
      smallest_text_px: Math.min(...sizes),
      largest_text_px: Math.max(...sizes),
      rows_in_sight: rows.filter(shown).length,
      row_px: rows.length ? rows.at(-1).getBoundingClientRect().height : null,
      map_share: map ? (map.width * map.height) / (pane.clientWidth * pane.clientHeight) : null,
      length_in_windows: pane.scrollHeight / pane.clientHeight,
      least_contrast: Math.min(...contrasts),
    };
  }, PAIRS);
  if (window === 'large') {
    images[`${direction}/${screen}`] = (await page.screenshot()).toString('base64');
  }
  await page.close();
  return Object.fromEntries(
    Object.entries(found).map(([name, value]) => [name, value === null ? null : round(value, 2)]),
  );
}

const results = { directions: {} };
await Promise.all(
  DIRECTIONS.map(async ([id]) => {
    results.directions[id] = {};
    for (const window of Object.keys(WINDOWS)) {
      results.directions[id][window] = {};
      for (const screen of SCREENS) {
        results.directions[id][window][screen] = await look(id, screen, window);
      }
    }
  }),
);

// Likeness of the thumbnails: mean distance of colour (OKLab, times 100), at 48 by 30 points.
{
  const page = await browser.newPage();
  const points = await page.evaluate(async (sources) => {
    const canvas = Object.assign(document.createElement('canvas'), { width: 48, height: 30 });
    const context = canvas.getContext('2d', { willReadFrequently: true });
    context.imageSmoothingQuality = 'high';
    const found = {};
    for (const [name, data] of Object.entries(sources)) {
      const image = new Image();
      image.src = `data:image/png;base64,${data}`;
      await image.decode();
      context.drawImage(image, 0, 0, 48, 30);
      found[name] = [...context.getImageData(0, 0, 48, 30).data];
    }
    return found;
  }, images);
  await page.close();
  const lab = (r, g, b) => {
    const [x, y, z] = [r, g, b]
      .map((v) => v / 255)
      .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    const l = Math.cbrt(0.4122214708 * x + 0.5363325363 * y + 0.0514459929 * z);
    const m = Math.cbrt(0.2119034982 * x + 0.6806995451 * y + 0.1073969566 * z);
    const s = Math.cbrt(0.0883024619 * x + 0.2817188376 * y + 0.6299787005 * z);
    return [
      0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
      1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
      0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    ];
  };
  const away = (a, b) => {
    let sum = 0;
    for (let k = 0; k < a.length; k += 4) {
      const [p, q] = [lab(a[k], a[k + 1], a[k + 2]), lab(b[k], b[k + 1], b[k + 2])];
      sum += Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2]);
    }
    return (100 * sum) / (a.length / 4);
  };
  results.thumbnails = {};
  for (const [id] of DIRECTIONS) {
    const [own, others] = [[], []];
    let closest = 0;
    for (const screen of SCREENS) {
      const mine = points[`${id}/${screen}`];
      const all = Object.entries(points)
        .filter(([name]) => name !== `${id}/${screen}`)
        .map(([name, data]) => ({ same: name.startsWith(`${id}/`), away: away(mine, data) }));
      own.push(...all.filter((item) => item.same).map((item) => item.away));
      others.push(...all.filter((item) => !item.same).map((item) => item.away));
      closest += all.sort((a, b) => a.away - b.away)[0].same ? 1 : 0;
    }
    const mean = (values) => values.reduce((a, b) => a + b, 0) / values.length;
    results.thumbnails[id] = {
      between_own_screens: round(mean(own)),
      to_other_directions: round(mean(others)),
      nearest_is_own: closest,
    };
  }
}
await browser.close();
await server.close();

const fr = (value) => String(value).replace('.', ',');
const row = (name, read) =>
  `| ${name} | ${DIRECTIONS.map(([id]) => read(results.directions[id], results.thumbnails[id])).join(' | ')} |`;
const least = (window, name) => (d) =>
  fr(Math.min(...SCREENS.map((screen) => d[window][screen][name])));
const percent = (value) => `${Math.round(100 * value)} %`;
const lines = [
  '# Ce qui se compte sur les douze compositions',
  '',
  'Fichier écrit par `replay/tests/lab_layout.mjs`. Ne pas le modifier à la main.',
  '',
  'Course complète, 1:41,2, sans la barre du laboratoire. Ces nombres ne disent rien du goût ni de la',
  'compréhension.',
  '',
  `| Mesure | ${DIRECTIONS.map(([, name]) => name).join(' | ')} |`,
  '| --- | ---: | ---: | ---: | ---: |',
  row(
    'Contraste le plus faible des textes',
    (d) => `${fr(round(d.large.course.least_contrast))} : 1`,
  ),
  row('Plus petit texte, 1440 × 900 (px)', least('large', 'smallest_text_px')),
  row('Plus petit texte, téléphone (px)', least('phone', 'smallest_text_px')),
  row('Plus grand texte, 1440 × 900 (px)', (d) =>
    fr(Math.max(...SCREENS.map((screen) => d.large[screen].largest_text_px))),
  ),
  row('Hauteur d’une ligne du classement (px)', (d) => fr(round(d.large.course.row_px))),
  row(
    'Voitures du classement visibles sans défiler, 1440 × 900',
    (d) => `${d.large.course.rows_in_sight} sur 20`,
  ),
  row('Même mesure, 1280 × 720', (d) => `${d.laptop.course.rows_in_sight} sur 20`),
  row('Même mesure, résultats, 1440 × 900', (d) => `${d.large.resultats.rows_in_sight} sur 20`),
  row('Part de la carte sur l’écran « course »', (d) => percent(d.large.course.map_share)),
  row('Longueur sur téléphone, en écrans : course, dépassement, résultats', (d) =>
    SCREENS.map((screen) => fr(round(d.phone[screen].length_in_windows))).join(' ; '),
  ),
  row('Vignettes : écart entre ses trois écrans', (_, t) => fr(t.between_own_screens)),
  row('Vignettes : écart avec les autres directions', (_, t) => fr(t.to_other_directions)),
  row(
    'Vignettes dont la plus proche est de la même direction',
    (_, t) => `${t.nearest_is_own} sur 3`,
  ),
  '',
  'Écart entre deux vignettes : différence moyenne de couleur, point par point, sur 48 × 30 points (OKLab × 100).',
  '',
];
mkdirSync(OUTPUT, { recursive: true });
writeFileSync(join(OUTPUT, 'layout.json'), `${JSON.stringify(results, null, 2)}\n`);
writeFileSync(join(OUTPUT, 'LAYOUT.md'), lines.join('\n'));
console.log(lines.join('\n'));
