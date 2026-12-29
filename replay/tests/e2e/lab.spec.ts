import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import { expect, PACKAGE, rows, test } from './base';

const DIRECTIONS = ['mur', 'chronometrie', 'planche', 'affiche'];
const SCREENS = ['course', 'depassement', 'resultats'];
const names = { course: /Course complète/, depassement: /Dépassement/, resultats: /Résultats/ };

const stage = (page: Page, rank = 0) => page.locator('.stage').nth(rank);
const map = (page: Page, rank = 0) => stage(page, rank).getByTestId('lab-cars');

/** Open a view of the laboratory, with its typefaces: a canvas is drawn again when they arrive. */
async function open(page: Page, query = ''): Promise<void> {
  await page.goto(`identity-lab.html?${query}`);
  await expect(stage(page)).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
}

async function seek(page: Page, time: number): Promise<void> {
  await stage(page)
    .getByRole('slider')
    .evaluate((element, value) => {
      const { set } = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value') ?? {};
      set?.call(element, String(value));
      element.dispatchEvent(new Event('input', { bubbles: true }));
    }, time);
}

test('is reached from the viewer, and goes back to it at the same instant', async ({ page }) => {
  await page.goto('');
  await page.getByRole('link', { name: /Identity Lab/ }).click();
  await expect(page).toHaveTitle('CHRONO / Identity Lab');
  await expect(stage(page)).toHaveAttribute('data-direction', 'mur');
  await seek(page, 250.4);
  await page.getByRole('button', { name: 'CHRONO Replay' }).click();
  await expect(page).toHaveTitle('CHRONO Replay');
  await expect(page.getByTestId('cars')).toHaveAttribute('data-time', '250.4');
});

test.describe('the engine', () => {
  // The race of the tests takes the place of the one of the site: its exports are in the repository.
  test.beforeEach(async ({ page }) => {
    await page.route('**/demos/full_race/**', (route) => {
      const path = new URL(route.request().url()).pathname.split('/full_race/')[1];
      return route.fulfill({ body: readFileSync(join(PACKAGE, path)) });
    });
  });

  for (const direction of DIRECTIONS) {
    test(`finds its cars where it put them: ${direction}`, async ({ page }) => {
      const positions = rows('positions.csv.gz');
      await open(page, `direction=${direction}&ecran=course&t=0`);
      let compared = 0;
      for (const time of [20, 47.3, 83.1, 109.8, 140.6]) {
        await seek(page, time);
        await expect(map(page)).toHaveAttribute('data-time', String(time));
        const present = positions.filter((row) => Number(row.time_s) === time);
        await expect(map(page)).toHaveAttribute('data-cars', String(present.length));
        const away = await map(page).evaluate(
          (element, places) => {
            const canvas = element as HTMLCanvasElement;
            const [x, y, scale] = (canvas.dataset.camera ?? '').split(' ').map(Number);
            const ratio = canvas.width / canvas.clientWidth;
            // Read from a copy: reading the canvas itself would change how it is drawn.
            const copy = document.createElement('canvas');
            [copy.width, copy.height] = [canvas.width, canvas.height];
            const context = copy.getContext('2d', {
              willReadFrequently: true,
            }) as CanvasRenderingContext2D;
            context.drawImage(canvas, 0, 0);
            // Farthest car from its own mark: the nearest drawn pixel, within a few pixels.
            return places.map(([mx, my]) => {
              const u = Math.round((canvas.clientWidth / 2 + (mx - x) * scale) * ratio);
              const v = Math.round((canvas.clientHeight / 2 - (my - y) * scale) * ratio);
              const { data } = context.getImageData(u - 6, v - 6, 13, 13);
              let least = Number.POSITIVE_INFINITY;
              for (let k = 0; k < 169; k++)
                if (data[4 * k + 3] > 100)
                  least = Math.min(least, Math.hypot((k % 13) - 6, Math.floor(k / 13) - 6));
              return least;
            });
          },
          present.map((row) => [Number(row.x_m), Number(row.y_m)]),
        );
        expect(Math.max(...away), `${direction} à ${time} s`).toBeLessThanOrEqual(1.5);
        compared += away.length;
      }
      expect(compared).toBeGreaterThan(15);
    });
  }
});

test('changes the direction without stopping, moving or loading the race', async ({ page }) => {
  await open(page, 'direction=mur&ecran=course&t=101.2');
  await page.getByRole('button', { name: 'Lecture', exact: true }).click();
  await expect
    .poll(async () => Number(await map(page).getAttribute('data-time')))
    .toBeGreaterThan(101.5);
  const asked: string[] = [];
  page.on('request', (request) => asked.push(new URL(request.url()).pathname));
  const started = await page.evaluate(() => performance.now());
  const before = Number(await map(page).getAttribute('data-time'));
  let last = before;
  for (const digit of ['2', '3', '4', '1', '4', '2']) {
    await page.keyboard.press(`Digit${digit}`);
    await expect(stage(page)).toHaveAttribute('data-direction', DIRECTIONS[Number(digit) - 1]);
    await expect(page.getByTestId('lab-car').locator('[data-cell=number]')).toHaveText('17');
    const time = Number(await map(page).getAttribute('data-time'));
    expect(time).toBeGreaterThanOrEqual(last);
    last = time;
  }
  const elapsed = ((await page.evaluate(() => performance.now())) - started) / 1000;
  // The race went on at its own pace, neither back nor ahead of the clock on the wall.
  expect(last - before).toBeLessThanOrEqual(elapsed + 0.1);
  await expect(stage(page).getByRole('button', { name: 'Pause' })).toBeVisible();
  // Only the typefaces that a direction needs may come, the first time that it is shown.
  expect(asked.filter((path) => !path.endsWith('.woff2'))).toEqual([]);
});

test('shows two directions on one clock, then one in full screen', async ({ page }) => {
  await open(page, 'direction=chronometrie&ecran=course&t=95');
  await page.getByLabel('Comparer à').selectOption('affiche');
  await expect(page.locator('.stage')).toHaveCount(2);
  await stage(page, 1).getByRole('button', { name: 'Lecture', exact: true }).click();
  await page.waitForTimeout(500);
  const read = () =>
    page
      .locator('.stage')
      .evaluateAll((stages) =>
        stages.map((item) => [
          (item.querySelector('[data-testid=lab-cars]') as HTMLElement).dataset.time,
          item.querySelector('[data-cell=clock]')?.textContent,
        ]),
      );
  for (let k = 0; k < 5; k++) {
    const [first, second] = await read();
    expect(second).toEqual(first);
    await page.waitForTimeout(60);
  }
  await page.keyboard.press('d');
  await expect(page.locator('.stage')).toHaveCount(1);
  await page.keyboard.press('f');
  await expect(page.locator('.lab-bar')).toBeHidden();
  const leave = page.getByRole('button', { name: 'Quitter le plein écran' });
  await leave.click();
  await expect(page.locator('.lab-bar')).toBeVisible();
  await expect(stage(page)).toHaveAttribute('data-direction', 'chronometrie');
});

test('is used without a mouse', async ({ page }) => {
  await open(page, 'direction=planche&ecran=depassement');
  await page.keyboard.press('Tab');
  const visited: string[] = [];
  for (let k = 0; k < 24; k++) {
    const { name, ring } = await page.evaluate(() => {
      const element = document.activeElement as HTMLElement;
      const style = getComputedStyle(element);
      return {
        name: element.getAttribute('aria-label') ?? element.textContent?.trim() ?? '',
        ring: style.outlineStyle !== 'none' && Number.parseFloat(style.outlineWidth) >= 2,
      };
    });
    if (name) expect(ring, `focus visible sur « ${name} »`).toBe(true);
    visited.push(name);
    await page.keyboard.press('Tab');
  }
  for (const wanted of ['Tentative suivante', 'Relire', 'Lecture', 'Instant de la course'])
    expect(visited).toContain(wanted);
});

for (const direction of DIRECTIONS) {
  test.describe(direction, () => {
    for (const [size, width, height] of [
      ['large', 1440, 900],
      ['phone', 390, 844],
    ] as const) {
      test(`has no known accessibility fault, ${size}`, async ({ page }) => {
        await page.setViewportSize({ width, height });
        for (const screen of SCREENS) {
          await open(page, `direction=${direction}&ecran=${screen}`);
          // The entrance of the figures lasts half a second.
          await page.waitForTimeout(700);
          // The playback stays at the bottom, above what scrolls: a button half under it would be
          // counted as too small. The whole page is therefore shown, once its ground is checked.
          const { ground, tall } = await stage(page).evaluate((element) => {
            const inner = element.firstElementChild as HTMLElement;
            const pane = element.parentElement as HTMLElement;
            const covered = inner.getBoundingClientRect().height >= pane.scrollHeight - 1;
            const { backgroundColor } = getComputedStyle(inner);
            return {
              ground: covered && backgroundColor !== 'rgba(0, 0, 0, 0)',
              tall: pane.scrollHeight - pane.clientHeight,
            };
          });
          expect(ground, `${screen} : le fond couvre toute la page`).toBe(true);
          await page.setViewportSize({ width, height: height + tall });
          const { violations } = await new AxeBuilder({ page })
            .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa', 'best-practice'])
            .analyze();
          expect(
            violations.map(
              ({ id, nodes }) =>
                `${screen} ${id}: ${nodes.map((node) => `${node.target} ${node.any[0]?.message ?? ''}`).join(' | ')}`,
            ),
          ).toEqual([]);
          await page.setViewportSize({ width, height });
        }
      });
    }

    test('stays legible whatever the state of the cars', async ({ page }) => {
      await open(page, `direction=${direction}&plein=1`);
      const seen = new Set<string>();
      // The selected car on the grid, free, behind another, held up, attacking, then arrived.
      for (const time of [0, 12, 30, 101.2, 160, 215, 304, 420, 600, 690]) {
        await seek(page, time);
        await page.evaluate(() =>
          Promise.all(document.getAnimations().map((animation) => animation.finished)),
        );
        seen.add((await stage(page).locator('[data-cell=state]').first().textContent()) ?? '');
        const { violations, incomplete } = await new AxeBuilder({ page })
          .include('.stage')
          .withRules(['color-contrast'])
          .analyze();
        const faint = violations.flatMap(({ nodes }) => nodes);
        // A text of the colour of its ground: axe takes it for a text that is hidden on purpose.
        const lost = incomplete
          .flatMap(({ nodes }) => nodes)
          .filter((node) => node.any.some(({ data }) => data?.messageKey === 'equalRatio'));
        expect([...faint, ...lost].map((node) => `${time} s ${node.target}`)).toEqual([]);
      }
      expect(seen.size).toBeGreaterThanOrEqual(4);
    });

    test('fits every window, with the playback at hand', async ({ page }) => {
      await open(page, `direction=${direction}`);
      for (const [width, height] of [
        [1920, 1080],
        [1366, 657],
        [1280, 720],
        [1240, 800],
        [1080, 810],
        [820, 1180],
        [390, 844],
        [360, 640],
      ]) {
        await page.setViewportSize({ width, height });
        for (const screen of SCREENS) {
          await page.getByRole('button', { name: names[screen as keyof typeof names] }).click();
          await page.evaluate(() =>
            Promise.all(document.getAnimations().map((animation) => animation.finished)),
          );
          const found = await page.evaluate(() => {
            const pane = document.querySelector('.lab-pane') as HTMLElement;
            const inside = (element: Element) => {
              const box = element.getBoundingClientRect();
              return box.left >= -1 && box.right <= window.innerWidth + 1;
            };
            const play = document.querySelector('.transport .play') as HTMLElement;
            const box = play.getBoundingClientRect();
            const top = document.elementFromPoint(
              box.left + box.width / 2,
              box.top + box.height / 2,
            );
            // Where the texts of the values are, and those that lie on one another.
            const pen = document
              .createElement('canvas')
              .getContext('2d') as CanvasRenderingContext2D;
            const values = [...pane.querySelectorAll('[data-cell]:not(.hidden)')]
              .map((element) => {
                const range = document.createRange();
                range.selectNodeContents(element);
                const name = `${element.getAttribute('data-cell')} ${element.textContent}`;
                const { left, right, top, bottom } = range.getBoundingClientRect();
                // The box of a text is higher than its letters: only what is drawn counts.
                const { fontWeight, fontSize, fontFamily } = getComputedStyle(element);
                pen.font = `${fontWeight} ${fontSize} ${fontFamily}`;
                const drawn = pen.measureText(element.textContent ?? '');
                const box = {
                  left,
                  right,
                  top: top + drawn.fontBoundingBoxAscent - drawn.actualBoundingBoxAscent,
                  bottom: bottom - drawn.fontBoundingBoxDescent + drawn.actualBoundingBoxDescent,
                };
                return { element, name, box };
              })
              .filter(({ box }) => box.right > box.left && box.bottom > box.top);
            const covered: string[] = [];
            values.forEach((a, k) => {
              for (const b of values.slice(k + 1)) {
                if (a.element.contains(b.element) || b.element.contains(a.element)) continue;
                const across =
                  Math.min(a.box.right, b.box.right) - Math.max(a.box.left, b.box.left);
                const down = Math.min(a.box.bottom, b.box.bottom) - Math.max(a.box.top, b.box.top);
                if (across > 1 && down > 1) covered.push(`${a.name} / ${b.name}`);
              }
            });
            return {
              covered,
              wide: pane.scrollWidth - pane.clientWidth,
              outside: [...pane.querySelectorAll('button, select, input, h3, .clock')]
                .filter((element) => !element.closest('[role=region]') && !inside(element))
                .map((element) => element.getAttribute('aria-label') ?? element.textContent),
              play: play === top || play.contains(top),
              small: [...pane.querySelectorAll('.transport button, .picker button, .view')]
                .map((element) => element.getBoundingClientRect())
                .filter((item) => item.height < (window.innerWidth < 700 ? 44 : 32)).length,
            };
          });
          expect(found, `${screen}, ${width} × ${height}`).toEqual({
            covered: [],
            wide: 0,
            outside: [],
            play: true,
            small: 0,
          });
        }
      }
    });

    test('keeps every text in its place, at every moment', async ({ page }) => {
      await open(page, `direction=${direction}&plein=1&voiture=17`);
      for (const [width, height] of [
        [1440, 900],
        [1366, 657],
        [1240, 800],
        [820, 1180],
        [390, 844],
      ]) {
        await page.setViewportSize({ width, height });
        for (const screen of ['a', 'b', 'c']) {
          await page.keyboard.press(screen);
          // The longest journal, then a time of more than ten minutes and the first arrivals.
          for (const time of [63, 304, 640]) {
            await seek(page, time);
            const outside = await stage(page).evaluate((element) =>
              [...(element.querySelector('.race, .pass, .results') as Element).children].flatMap(
                (cell) => {
                  const place = cell.getBoundingClientRect();
                  const texts = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
                  const found: string[] = [];
                  while (texts.nextNode()) {
                    const { currentNode: text } = texts;
                    const parent = text.parentElement as HTMLElement;
                    if (!text.textContent?.trim()) continue;
                    if (parent.closest('.hidden, [role=region], option')) continue;
                    // The box of the largest figures is higher than what is drawn.
                    if (Number.parseFloat(getComputedStyle(parent).fontSize) > 60) continue;
                    const range = document.createRange();
                    range.selectNodeContents(text);
                    const { bottom, right } = range.getBoundingClientRect();
                    if (bottom > place.bottom + 3 || right > place.right + 3) {
                      found.push(`${cell.className} : ${text.textContent}`);
                    }
                  }
                  return getComputedStyle(cell).overflowY === 'visible' ? found : [];
                },
              ),
            );
            expect(outside, `${screen}, ${time} s, ${width} × ${height}`).toEqual([]);
            // On a large screen, no table has to be moved to be read whole.
            const cut = await stage(page).evaluate((element) =>
              [...element.querySelectorAll('[role=region]')]
                .filter((region) => region.scrollWidth > region.clientWidth + 1)
                .map((region) => region.getAttribute('aria-label')),
            );
            if (width >= 1240) expect(cut, `${screen}, ${width} × ${height}`).toEqual([]);
          }
        }
      }
    });

    test('does not tell how an attempt ends while it is going on', async ({ page }) => {
      // One that succeeds and one that is given up, one second before their end and one second after.
      for (const [id, end, word] of [
        [26, 136.3, /réussie|passé/i],
        [9, 45.1, /annulée/i],
      ] as const) {
        const words = async (time: number) => {
          await page.goto(
            `identity-lab.html?direction=${direction}&ecran=depassement&tentative=${id}&t=${time}`,
          );
          await expect(page.locator('.stage [data-cell=outcome]')).toBeVisible();
          await expect(page.locator('.stage svg text').first()).toBeAttached();
          return page.locator('.stage').innerText();
        };
        expect(await words(end - 1)).not.toMatch(word);
        expect(await words(end + 1)).toMatch(word);
      }
    });

    test('keeps its map still while the journal grows', async ({ page }) => {
      await open(page, `direction=${direction}&plein=1&voiture=17`);
      for (const [width, height] of [
        [1440, 900],
        [1280, 720],
        [1240, 800],
        [390, 844],
      ]) {
        await page.setViewportSize({ width, height });
        await seek(page, 100);
        const first = await stage(page).locator('.circuit').boundingBox();
        for (const time of [0, 30, 63, 215, 304, 420, 600, 690]) {
          await seek(page, time);
          const box = await stage(page).locator('.circuit').boundingBox();
          for (const side of ['x', 'y', 'width', 'height'] as const) {
            const moved = Math.abs((box?.[side] ?? 0) - (first?.[side] ?? 1e6));
            expect(moved, `${side} at ${time} s, ${width} × ${height}`).toBeLessThanOrEqual(1);
          }
        }
      }
    });

    test('keeps its figures aligned: every digit has the same width', async ({ page }) => {
      const spread = () =>
        page.evaluate(() => {
          const cells = [
            ...document.querySelectorAll<HTMLElement>(
              '.stage .clock, [data-cell=gap], [data-cell=speed], [data-cell=time], [data-cell=best]',
            ),
          ].filter((element) => element.getClientRects().length > 0);
          return cells.map((element) => {
            const probe = document.createElement('span');
            element.append(probe);
            const widths = [...'0123456789'].map((digit) => {
              probe.textContent = digit.repeat(8);
              return probe.getBoundingClientRect().width / 8;
            });
            const size = Number.parseFloat(getComputedStyle(probe).fontSize);
            probe.remove();
            return (Math.max(...widths) - Math.min(...widths)) / size;
          });
        });
      for (const screen of ['course', 'resultats']) {
        await open(page, `direction=${direction}&ecran=${screen}`);
        await page.waitForTimeout(700);
        const found = await spread();
        expect(found.length).toBeGreaterThan(5);
        // Less than a quarter of a percent of the size of the text: half a pixel for 200 pixels.
        expect(Math.max(...found)).toBeLessThan(0.0025);
      }
    });

    test('moves nothing on its own when the user asks for less motion', async ({ page }) => {
      await page.emulateMedia({ reducedMotion: 'reduce' });
      for (const screen of SCREENS) {
        await open(page, `direction=${direction}&ecran=${screen}`);
        expect(await page.evaluate(() => document.getAnimations().length)).toBe(0);
      }
      // The race itself still plays: the user started it.
      await page.keyboard.press('Space');
      await expect(stage(page).getByRole('button', { name: 'Pause' })).toBeVisible();
    });
  });
}
