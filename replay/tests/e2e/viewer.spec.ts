import { readdirSync, readFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import { zipSync } from 'fflate';
import { cars, EXPORT, expect, openRace, PACKAGE, rows, seek, test, timeOf } from './base';

/** The package of the tests, as an archive. `edit` changes its files. */
function archive(edit: (files: Record<string, Uint8Array>) => void = () => undefined): Buffer {
  const files = Object.fromEntries(
    readdirSync(PACKAGE, { recursive: true, withFileTypes: true })
      .filter((entry) => entry.isFile())
      .map((entry) => join(entry.parentPath, entry.name))
      .map((path) => [
        relative(PACKAGE, path).replaceAll('\\', '/'),
        new Uint8Array(readFileSync(path)),
      ]),
  );
  edit(files);
  return Buffer.from(zipSync(files));
}

const give = (page: Page, buffer: Buffer, name = 'race.zip') =>
  page
    .getByLabel('Ouvrir une archive .zip')
    .setInputFiles({ name, mimeType: 'application/zip', buffer });

async function openFixture(page: Page): Promise<void> {
  await page.goto('');
  await give(page, archive());
  await page.getByRole('button', { name: 'Charger la course' }).click();
  await expect(cars(page)).toHaveAttribute('data-cars', '5');
}

test.describe('an imported race', () => {
  test('is drawn, pixel by pixel, where the engine put the cars', async ({ page }) => {
    await openFixture(page);
    const positions = rows('positions.csv.gz');
    const colours: Record<string, number[]> = {};
    let compared = 0;
    for (const time of [20, 33.3, 47.3, 70, 83.1, 96.5, 109.8, 125.2, 140.6]) {
      await seek(page, time);
      const [x, y, scale] = ((await cars(page).getAttribute('data-camera')) ?? '')
        .split(' ')
        .map(Number);
      const present = positions.filter((row) => Number(row.time_s) === time);
      await expect(cars(page)).toHaveAttribute('data-cars', String(present.length));
      for (const row of present) {
        const [mx, my] = [Number(row.x_m), Number(row.y_m)];
        // A car hidden by another one cannot be seen: only those that stand apart are compared.
        const alone = present.every(
          (other) =>
            other === row ||
            Math.hypot(Number(other.x_m) - mx, Number(other.y_m) - my) * scale > 32,
        );
        if (!alone) continue;
        const found = await cars(page).evaluate(
          (element, [cx, cy, s, px, py]) => {
            const canvas = element as HTMLCanvasElement;
            const ratio = canvas.width / canvas.clientWidth;
            const [u, v] = [
              (canvas.clientWidth / 2 + (px - cx) * s) * ratio,
              (canvas.clientHeight / 2 - (py - cy) * s) * ratio,
            ];
            // On both sides of the number, inside the disc: the same colour.
            const copy = document.createElement('canvas');
            copy.width = canvas.width;
            copy.height = canvas.height;
            const context = copy.getContext('2d', {
              willReadFrequently: true,
            }) as CanvasRenderingContext2D;
            context.drawImage(canvas, 0, 0);
            return [-1, 1].map((side) =>
              Array.from(
                context.getImageData(Math.round(u), Math.round(v + side * 6.5 * ratio), 1, 1).data,
              ),
            );
          },
          [x, y, scale, mx, my],
        );
        const model = { car03: 'a', car08: 'b', car14: 'b', car21: 'b', car27: 'c' }[row.car] ?? '';
        colours[model] ??= found[0];
        // The edge of the number may lightly tint a pixel. The models are much further apart.
        for (const colour of found) {
          const away = Math.max(...colour.map((value, k) => Math.abs(value - colours[model][k])));
          expect(away, `${row.car} à ${time} s : ${colour}`).toBeLessThan(12);
        }
        compared++;
      }
    }
    expect(compared).toBeGreaterThan(12);
    const [a, b, c] = Object.values(colours);
    for (const [one, other] of [
      [a, b],
      [a, c],
      [b, c],
    ]) {
      expect(Math.max(...one.map((value, k) => Math.abs(value - other[k])))).toBeGreaterThan(50);
      expect(one[3]).toBe(255);
    }
  });

  test('gives the classification of the engine in the page', async ({ page }) => {
    await openFixture(page);
    const history = rows('classification_history.csv');
    for (const time of [5, 52, 111, 150]) {
      await seek(page, time);
      const wanted = history.filter((row) => Number(row.time_s) === time);
      const shown = await page
        .locator('.leaderboard tbody tr')
        .evaluateAll((lines) =>
          lines.map((line) => [
            line.getAttribute('data-car'),
            line.children[0].textContent,
            line.children[4].textContent,
          ]),
        );
      expect(shown.slice(0, 5)).toEqual(wanted.map((row) => [row.car, row.position, row.laps]));
    }
  });

  test('is read from a folder as well', async ({ page }) => {
    await page.goto('');
    await page.getByLabel('Ouvrir un dossier').setInputFiles(PACKAGE);
    await expect(page.getByTestId('summary')).toContainText('SHA-256 identiques');
    await page.getByRole('button', { name: 'Annuler' }).click();
    await expect(page.getByRole('heading', { name: 'Courses fournies' })).toBeVisible();
  });

  test('is refused, with the reason, when it is wrong', async ({ page }) => {
    await page.goto('');
    const alert = page.getByRole('alert');
    await give(
      page,
      archive((files) => files['events.json'].fill(32, 50, 60)),
    );
    await expect(alert).toContainText('events.json : contenu modifié ou abîmé');
    await give(
      page,
      archive((files) => delete files['positions/0002.bin']),
    );
    await expect(alert).toContainText('positions/0002.bin : ce fichier manque');
    const text = new TextDecoder().decode(readFileSync(join(PACKAGE, 'manifest.json')));
    const changed = text.replace(/"version": "1\.\d+\.\d+"/, '"version": "2.0.0"');
    expect(changed).not.toBe(text);
    const later = new TextEncoder().encode(changed);
    await give(
      page,
      archive((files) => (files['manifest.json'] = later)),
    );
    await expect(alert).toContainText('Ce paquet est en version 2.0.0');
    await give(page, Buffer.from('hello'), 'hello.zip');
    await expect(alert).toContainText('hello.zip : archive illisible');
    await page.getByLabel('Ouvrir un dossier').setInputFiles(EXPORT);
    await expect(alert).toContainText('chrono replay prepare');
    // After all these refusals, a right one still opens.
    await give(page, archive());
    await expect(page.getByTestId('summary')).toBeVisible();
    await expect(alert).toHaveCount(0);
  });
});

test.describe('the playback', () => {
  test('runs at the time of the clock on the wall', async ({ page }) => {
    await openRace(page, 'full_race', 100);
    for (const [rate, seconds] of [
      ['1×', 2],
      ['8×', 2],
    ] as const) {
      await page.getByRole('button', { name: rate, exact: true }).click();
      await page.keyboard.press('Space');
      await expect.poll(() => timeOf(page)).toBeGreaterThan(100);
      const measure = () =>
        cars(page).evaluate(
          (element) =>
            new Promise<number[]>((resolve) =>
              requestAnimationFrame((now) =>
                // After the images of this instant have been drawn.
                setTimeout(() => resolve([now, Number((element as HTMLElement).dataset.time)])),
              ),
            ),
        );
      const [from, start] = await measure();
      await page.waitForTimeout(1000 * seconds);
      const [to, end] = await measure();
      await page.keyboard.press('Space');
      const speed = (1000 * (end - start)) / (to - from);
      expect(Math.abs(speed / Number.parseFloat(rate) - 1)).toBeLessThan(0.03);
    }
  });

  test('answers to the keyboard, except in the fields', async ({ page }) => {
    await openRace(page, 'sprint', 60);
    await page.keyboard.press('ArrowRight');
    await expect(cars(page)).toHaveAttribute('data-time', '65');
    await page.keyboard.press('Shift+ArrowLeft');
    await expect(page.getByTestId('time')).toHaveText('1:04,9');
    // A list keeps its own arrows.
    await page.getByLabel('Écart affiché').focus();
    const before = await timeOf(page);
    await page.keyboard.press('ArrowDown');
    expect(await timeOf(page)).toBe(before);
    // After a click on a button, the space bar still plays.
    await page.getByRole('button', { name: 'Vue générale' }).click();
    await page.keyboard.press('Space');
    await expect.poll(() => timeOf(page)).toBeGreaterThan(before);
    await page.keyboard.press('Space');
    // The tabs are used with the arrows.
    await page.getByRole('tab', { name: 'Voiture' }).focus();
    await page.keyboard.press('ArrowRight');
    await expect(page.getByRole('tab', { name: 'Événements' })).toHaveAttribute(
      'aria-selected',
      'true',
    );
    // Reached with the keyboard, a button does its own work: here, the first record.
    await page.getByRole('button', { name: 'Relevé précédent' }).focus();
    await page.keyboard.press('Tab');
    await expect(page.getByRole('button', { name: 'Lecture', exact: true })).toBeFocused();
    await page.keyboard.press('Tab');
    const time = await timeOf(page);
    await page.keyboard.press('Space');
    await expect.poll(() => timeOf(page)).toBeCloseTo(Math.floor(time * 10 + 1) / 10, 6);
    await expect(page.getByRole('button', { name: 'Lecture', exact: true })).toBeVisible();
  });

  test('stops when positions are missing, and goes on when they come back', async ({
    page,
    watched,
  }) => {
    await page.route('**/positions/0005.bin', (route) => route.abort());
    await openRace(page, 'sprint', 10);
    await page.getByRole('slider').fill('160');
    await expect(page.getByText(/Lecture arrêtée.*0005\.bin/)).toBeVisible();
    await page.unroute('**/positions/0005.bin');
    await seek(page, 161);
    await expect(page.getByText(/Lecture arrêtée/)).toHaveCount(0);
    await expect(cars(page)).toHaveAttribute('data-cars', '8');
    // The browser itself reports the interrupted download.
    watched.splice(0, watched.length, ...watched.filter((text) => !/ERR_FAILED/.test(text)));
  });
});

test.describe('the page', () => {
  const screens: [string, (page: Page) => Promise<unknown>][] = [
    ['the first screen', (page) => page.goto('')],
    ['a race', (page) => openRace(page, 'sprint', 66)],
    [
      'a race, in wider letters',
      async (page) => {
        await openRace(page, 'sprint', 200);
        await page.addStyleTag({ content: 'table { letter-spacing: 0.12em }' });
        const laps = page.getByRole('region', { name: 'Tableau des tours' });
        await laps.focus();
        await page.keyboard.press('ArrowRight');
        await expect.poll(() => laps.evaluate((table) => table.scrollLeft)).toBeGreaterThan(0);
        expect(await timeOf(page)).toBe(200);
      },
    ],
    [
      'the events',
      async (page) => {
        await openRace(page, 'sprint', 66);
        await page.getByRole('tab', { name: 'Événements' }).click();
      },
    ],
    [
      'an overtake',
      async (page) => {
        await openRace(page, 'sprint', 66);
        await page.getByRole('tab', { name: 'Dépassements' }).click();
        await page.locator('[data-attempt] button').first().click();
        await page.keyboard.press('Space');
      },
    ],
    [
      'the moments',
      async (page) => {
        await openRace(page, 'sprint', 66);
        await page.getByRole('tab', { name: 'Moments' }).click();
        await page.getByRole('button', { name: 'Garder cet instant' }).click();
      },
    ],
    [
      'the results',
      async (page) => {
        await openRace(page, 'sprint', 66);
        await page.getByRole('button', { name: 'Résultats' }).click();
      },
    ],
  ];
  for (const [name, open] of screens) {
    test(`has no known accessibility fault: ${name}`, async ({ page }) => {
      await open(page);
      const { violations } = await new AxeBuilder({ page })
        .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
        .analyze();
      expect(
        violations.map(({ id, nodes }) => `${id}: ${nodes.map((node) => node.target).join(' | ')}`),
      ).toEqual([]);
    });
  }

  for (const [width, height] of [
    [390, 844],
    [768, 1024],
    [1024, 768],
    [1280, 720],
    [1920, 1080],
  ]) {
    test(`fits a window of ${width} by ${height}`, async ({ page }) => {
      await page.setViewportSize({ width, height });
      await openRace(page, 'full_race', 300);
      const wide = () =>
        page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
      expect(await wide()).toBeLessThanOrEqual(0);
      // The map and the playback are at hand without moving the page.
      await expect(cars(page)).toBeInViewport({ ratio: 0.5 });
      await expect(page.getByRole('button', { name: 'Lecture', exact: true })).toBeInViewport();
      const box = await cars(page).boundingBox();
      expect(box?.width).toBeGreaterThan(300);
      expect(box?.height).toBeGreaterThan(200);
      await page.getByRole('button', { name: 'Résultats' }).click();
      await expect(page.getByTestId('final')).toBeVisible();
      expect(await wide()).toBeLessThanOrEqual(0);
    });
  }

  test('draws again when the window changes, on the same places', async ({ page }) => {
    await openRace(page, 'sprint', 66);
    const scale = async () =>
      Number(((await cars(page).getAttribute('data-camera')) ?? '').split(' ')[2]);
    const before = await scale();
    await page.setViewportSize({ width: 1440, height: 560 });
    await expect.poll(scale).toBeLessThan(before);
    await expect(cars(page)).toHaveAttribute('data-time', '66');
  });

  test('never shows an empty map when its size changes', async ({ page }) => {
    await page.goto('?course=sprint&t=66');
    await expect(cars(page)).toHaveAttribute('data-time', '66');
    await page.getByRole('button', { name: 'Résultats' }).click();
    await expect(page.getByTestId('final')).toBeVisible();
    const painted = await page.evaluate(
      () =>
        new Promise<number>((resolve) => {
          const box = document.querySelector('.canvases') as HTMLElement;
          const canvas = box.querySelector('canvas') as HTMLCanvasElement;
          // Called after the observer of the map, just before the browser shows the image.
          new ResizeObserver(() => {
            if (!canvas.width) return;
            const { data } =
              canvas.getContext('2d')?.getImageData(0, 0, canvas.width, canvas.height) ?? {};
            resolve(data?.filter((value, rank) => rank % 4 === 3 && value > 0).length ?? 0);
          }).observe(box);
          document.querySelector<HTMLElement>('.results header button')?.click();
        }),
    );
    expect(painted).toBeGreaterThan(1000);
  });

  test('moves nothing on its own when the user asks for less motion', async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await openRace(page, 'sprint', 66);
    expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
    const moving = await page
      .getByRole('button', { name: 'Vue générale' })
      .evaluate((element) => getComputedStyle(element).transitionDuration);
    expect(moving).toBe('0s');
    await page.waitForTimeout(200);
    expect(await timeOf(page)).toBe(66);
  });
});
